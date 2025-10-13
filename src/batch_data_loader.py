#!/usr/bin/env python3
"""
Batch Data Loader for Agentic Grader

Standalone script for loading and validating math olympiad problem data
from various sources (JSON files, directory structures, Excel files).
Supports both single and multi-student solution formats.

Usage:
    # Load and validate existing problems
    python src/batch_data_loader.py --input data/problems.json --output problems_validated.json
    python src/batch_data_loader.py --input data/problems_dir/ --format directory --output problems.json
    python src/batch_data_loader.py --input data/problems.xlsx --format excel --output problems.json
    
    # Add new student solutions to existing problems
    python src/batch_data_loader.py --input intermediate_results.json --format pysondb --add-students example_new_students.json --update-database --stats
    
    # Load from PysonDB and show statistics
    python src/batch_data_loader.py --input intermediate_results.json --format pysondb --stats --validate-only
"""

import argparse
import sys
import json
from pathlib import Path
from typing import List, Dict, Any

# Add project root to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.core.data_loader import DataLoaderService
from src.data_structures.problem import ProblemData


def filter_problems(problems: List[ProblemData], problem_ids: List[str]) -> List[ProblemData]:
    """Filter problems by specific IDs."""
    if not problem_ids:
        return problems
    
    filtered = []
    for problem in problems:
        if problem.problem_id in problem_ids:
            filtered.append(problem)
    
    return filtered


def limit_problems(problems: List[ProblemData], max_problems: int) -> List[ProblemData]:
    """Limit the number of problems."""
    if max_problems <= 0:
        return problems
    
    return problems[:max_problems]


def get_problem_statistics(problems: List[ProblemData]) -> Dict[str, Any]:
    """Calculate statistics about the loaded problems."""
    if not problems:
        return {
            'total_problems': 0,
            'total_student_solutions': 0,
            'avg_expert_solutions': 0.0,
            'avg_student_solutions': 0.0,
            'problems_with_metadata': 0,
            'problems_with_tags': 0,
            'tag_percentage': 0.0
        }
    
    total_expert_solutions = sum(len(p.expert_solutions) for p in problems)
    total_student_solutions = sum(p.student_count for p in problems)
    problems_with_metadata = sum(1 for p in problems if p.problem_metadata or p.student_metadata)
    problems_with_tags = sum(1 for p in problems if p.problem_metadata and p.problem_metadata.get('tags'))
    
    return {
        'total_problems': len(problems),
        'total_student_solutions': total_student_solutions,
        'avg_expert_solutions': total_expert_solutions / len(problems) if problems else 0.0,
        'avg_student_solutions': total_student_solutions / len(problems) if problems else 0.0,
        'problems_with_metadata': problems_with_metadata,
        'problems_with_tags': problems_with_tags,
        'tag_percentage': (problems_with_tags / len(problems)) * 100 if problems else 0.0
    }


def export_problems_to_json(problems: List[ProblemData], output_file: str):
    """Export problems to JSON file using new multi-student format."""
    problems_data = []
    for problem in problems:
        problem_dict = problem.to_dict()
        problems_data.append(problem_dict)
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(problems_data, f, indent=2, ensure_ascii=False)


def add_new_student_solutions(loader: DataLoaderService, existing_problems: Dict[str, ProblemData], 
                            new_solutions_data: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    """
    Add new student solutions to existing problems following excel_mongo pattern.
    
    Process:
    1. Check if problem URL exists in PysonDB
    2. If exists, add new student solution (with duplication check)  
    3. If doesn't exist, try to fetch from MongoDB to create new problem
    4. If not in MongoDB either, print warning
    
    Args:
        loader: DataLoaderService instance for MongoDB access
        existing_problems: Dictionary mapping problem_id to ProblemData
        new_solutions_data: List of dictionaries with new student solution data
        
    Returns:
        Dictionary mapping problem_id to list of new student IDs added
    """
    from src.data_ingestion.mongo_client import MongoDataFetcher
    
    added_students = {}
    created_problems = {}
    mongo_fetcher = MongoDataFetcher()
    
    # Check MongoDB availability
    if not mongo_fetcher.is_available():
        print("Warning: MongoDB not available. Only existing problems in PysonDB will be updated.")
    
    for solution_data in new_solutions_data:
        problem_url = solution_data.get('problem_url')
        student_solution = solution_data.get('student_solution', '')
        student_metadata = solution_data.get('student_metadata', {})
        
        if not problem_url or not student_solution:
            print(f"Warning: Skipping incomplete solution data: {solution_data}")
            continue
        
        # Step 1: Check if problem URL exists in PysonDB
        problem_id = None
        existing_problem = None
        
        for pid, problem in existing_problems.items():
            if problem.problem_metadata.get('url') == problem_url:
                problem_id = pid
                existing_problem = problem
                break
        
        if existing_problem:
            # Step 2: Problem exists - check for duplicate and add student solution
            print(f"Found existing problem {problem_id} for URL: {problem_url}")
            
            # Check for duplication using simple string matching
            is_duplicate = False
            for existing_student_id, existing_solution in existing_problem.student_solutions.items():
                if existing_solution.strip() == student_solution.strip():
                    print(f"  ⚠ Duplicate solution detected for {existing_student_id}, skipping")
                    is_duplicate = True
                    break
            
            if not is_duplicate:
                # Add new student solution
                new_student_id = existing_problem.add_student_solution(
                    student_solution, student_metadata
                )
                
                if problem_id not in added_students:
                    added_students[problem_id] = []
                added_students[problem_id].append(new_student_id)
                
                print(f"  ✓ Added student solution {new_student_id} to problem {problem_id}")
        
        else:
            # Step 3: Problem doesn't exist in PysonDB - try MongoDB
            if mongo_fetcher.is_available():
                print(f"Problem not found in PysonDB, checking MongoDB for URL: {problem_url}")
                
                mongo_doc = mongo_fetcher.fetch_problem_data(problem_url)
                
                if mongo_doc:
                    # Create new problem from MongoDB data
                    print(f"  ✓ Found problem data in MongoDB")
                    
                    new_problem = _create_problem_from_mongo_and_solution(
                        mongo_doc, student_solution, student_metadata, problem_url
                    )
                    
                    # Add to existing problems dict
                    existing_problems[new_problem.problem_id] = new_problem
                    
                    # Track creation
                    created_problems[new_problem.problem_id] = problem_url
                    added_students[new_problem.problem_id] = ['S1']  # First student
                    
                    print(f"  ✓ Created new problem {new_problem.problem_id} with student S1")
                
                else:
                    # Step 4: Not found in MongoDB either
                    print(f"  ✗ Warning: Problem URL not found in MongoDB: {problem_url}")
            else:
                print(f"  ✗ Warning: MongoDB not available, cannot create new problem for URL: {problem_url}")
    
    # Summary
    if created_problems:
        print(f"\nCreated {len(created_problems)} new problems from MongoDB:")
        for problem_id, url in created_problems.items():
            print(f"  {problem_id}: {url}")
    
    return added_students


def _create_problem_from_mongo_and_solution(mongo_doc: Dict[str, Any], student_solution: str, 
                                          student_metadata: Dict[str, Any], problem_url: str) -> ProblemData:
    """
    Create ProblemData from MongoDB document and student solution.
    Similar to excel_mongo _create_problem_data method.
    """
    # Extract problem statement and posts from MongoDB
    problem_statement = mongo_doc.get('problem', '')
    posts = mongo_doc.get('posts', [])
    
    # Create unique problem ID
    problem_id = f"problem_{mongo_doc.get('_id', 'unknown')}"
    
    # Split metadata between problem and student
    problem_metadata = {
        'url': problem_url,
        'mongo_id': str(mongo_doc.get('_id', '')),
        'tags': mongo_doc.get('tags', []),
    }
    
    # Create ProblemData with new format
    problem_dict = {
        'problem_id': problem_id,
        'problem_statement': problem_statement,
        'expert_solutions': posts,
        'student_solutions': {'S1': student_solution},
        'problem_metadata': problem_metadata,
        'student_metadata': {'S1': student_metadata}
    }
    problem_data = ProblemData.from_dict(problem_dict)
    
    return problem_data


def load_new_student_solutions_from_file(file_path: str) -> List[Dict[str, Any]]:
    """
    Load new student solutions from a JSON file.
    
    Expected format:
    [
        {
            "problem_url": "https://...",
            "student_solution": "Solution text...",
            "student_metadata": {
                "correctness": "Correct",
                "final_comments": "Good solution",
                "grade": 7,
                "run": 2,
                "model": "gemini-2.0"
            }
        },
        ...
    ]
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if not isinstance(data, list):
            raise ValueError("File must contain a list of student solution objects")
        
        return data
    
    except Exception as e:
        print(f"Error loading new student solutions from {file_path}: {e}")
        raise


def main():
    parser = argparse.ArgumentParser(description="Load and validate math olympiad problem data")
    
    parser.add_argument("--input", "-i", required=True, 
                       help="Input file path (JSON) or directory path")
    parser.add_argument("--output", "-o", 
                       help="Output JSON file path (optional)")
    parser.add_argument("--format", "-f", choices=["json", "directory", "excel", "excel_mongo", "pysondb", "auto"], default="auto",
                       help="Input format: 'json', 'directory', 'excel', 'excel_mongo', 'pysondb', or 'auto' for auto-detection")
    parser.add_argument("--validate-only", "-v", action="store_true",
                       help="Only validate data, don't save output")
    parser.add_argument("--problem-ids", nargs="*",
                       help="Specific problem IDs to load (optional)")
    parser.add_argument("--max-problems", type=int, default=-1,
                       help="Maximum number of problems to load (-1 for all)")
    parser.add_argument("--stats", "-s", action="store_true",
                       help="Show statistics about loaded problems")
    parser.add_argument("--pysondb-path", default="intermediate_results.json",
                       help="Path to PysonDB database file")
    parser.add_argument("--batch-name", 
                       help="Batch name for Excel processing (optional)")
    parser.add_argument("--add-students", 
                       help="Path to JSON file containing new student solutions to add to existing problems")
    parser.add_argument("--update-database", action="store_true",
                       help="Update the PysonDB database with new student solutions")
    
    args = parser.parse_args()
    
    # When format is pysondb, use input as pysondb_path if not explicitly set
    if args.format == "pysondb":
        # Check if pysondb_path was explicitly set by user (not default)
        if args.pysondb_path == "intermediate_results.json":  # Default value
            args.pysondb_path = args.input
            print(f"Using input file as PysonDB path: {args.pysondb_path}")
    
    # Auto-create PysonDB file if it doesn't exist
    if args.format == "pysondb" and not Path(args.pysondb_path).exists():
        print(f"PysonDB file {args.pysondb_path} doesn't exist, creating empty database...")
        try:
            empty_db = {"data": []}
            with open(args.pysondb_path, 'w', encoding='utf-8') as f:
                json.dump(empty_db, f, indent=2)
            print(f"✓ Created empty PysonDB file: {args.pysondb_path}")
        except Exception as e:
            print(f"❌ Error creating PysonDB file: {e}")
            sys.exit(1)
    
    # Initialize data loader
    loader = DataLoaderService(pysondb_path=args.pysondb_path)
    
    try:
        # Load problems using the unified interface
        print(f"Loading problems from: {args.input}")
        
        if args.format == "excel" and args.batch_name:
            # Use Excel + MongoDB processing with batch name
            problems = loader.process_excel_file(args.input, args.batch_name)
        else:
            # Use the unified load_data method
            problems = loader.load_data(args.input, args.format)
        
        print(f"Successfully loaded {len(problems)} problems")
        
        # Filter problems if specified
        if args.problem_ids:
            problems = filter_problems(problems, args.problem_ids)
            print(f"Filtered to {len(problems)} problems matching specified IDs")
        
        # Limit problems if specified
        if args.max_problems > 0:
            problems = limit_problems(problems, args.max_problems)
            print(f"Limited to {args.max_problems} problems")
        
        # Handle adding new student solutions if specified
        if args.add_students:
            print(f"\nAdding new student solutions from: {args.add_students}")
            
            # Load new student solutions
            new_solutions_data = load_new_student_solutions_from_file(args.add_students)
            print(f"Loaded {len(new_solutions_data)} new student solutions")
            
            # Convert problems list to dictionary for easier lookup
            existing_problems = {p.problem_id: p for p in problems}
            
            # Add new student solutions using excel_mongo pattern
            added_students = add_new_student_solutions(loader, existing_problems, new_solutions_data)
            
            # Update problems list with any newly created problems
            problems = list(existing_problems.values())
            
            # Show what was added
            total_added = sum(len(students) for students in added_students.values())
            print(f"\nProcessing summary:")
            print(f"  Added {total_added} new student solutions to {len(added_students)} problems")
            for problem_id, student_ids in added_students.items():
                print(f"    {problem_id}: {', '.join(student_ids)}")
            
            # Update database if requested
            if args.update_database:
                print(f"\nUpdating PysonDB database...")
                from src.storage.cache_manager import PysonDBManager
                from datetime import datetime
                
                db_manager = PysonDBManager(args.pysondb_path)
                batch_timestamp = f"student_additions_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                
                for problem_id in added_students.keys():
                    problem_data = existing_problems[problem_id]
                    # Use save_problem_data with empty results list since we're just adding student data
                    db_manager.save_problem_data(problem_data, [], batch_timestamp)
                
                print(f"Database updated with new student solutions")
        
        # Show statistics if requested
        if args.stats:
            stats = get_problem_statistics(problems)
            print(f"\nProblem Statistics:")
            print(f"  Total problems: {stats['total_problems']}")
            print(f"  Total student solutions: {stats['total_student_solutions']}")
            print(f"  Average expert solutions per problem: {stats['avg_expert_solutions']:.1f}")
            print(f"  Average student solutions per problem: {stats['avg_student_solutions']:.1f}")
            print(f"  Problems with metadata: {stats['problems_with_metadata']}")
            print(f"  Problems with tags: {stats['problems_with_tags']} ({stats['tag_percentage']:.1f}%)")
        
        # Show processing statistics for Excel files
        if args.format in ["excel", "excel_mongo"] and args.batch_name:
            try:
                processing_stats = loader.get_processing_statistics(args.batch_name)
                print(f"\nProcessing Statistics:")
                for key, value in processing_stats.items():
                    print(f"  {key}: {value}")
            except Exception as e:
                print(f"Could not retrieve processing statistics: {e}")
        
        # Save output if specified and not validation-only
        if args.output and not args.validate_only:
            export_problems_to_json(problems, args.output)
            print(f"Saved {len(problems)} problems to: {args.output}")
        
        print(f"\nData loading completed successfully!")
        print(f"Loaded {len(problems)} valid problems")
        
        return problems
        
    except Exception as e:
        print(f"Error loading data: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main() 