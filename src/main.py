"""
Main Entry Point for Agentic Grader

Hydra-based entry point for running the agentic grader system
with various model configurations and workflow options.
"""

import json
import os
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional
import hydra
from omegaconf import DictConfig, OmegaConf

# Add project root to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.core.grader import MathOlympiadGrader
from src.core.data_loader import DataLoaderService
from src.storage.cache_manager import PysonDBManager
from src.config_handler.hydra_config import (
    create_config_manager,
    validate_hydra_config, 
    get_config_name_from_hydra
)
from src.data_structures.problem import ProblemData
from src.data_structures.enums import SolutionAnalysisType, RubricDesignType, GraderType, ReferenceSelectionType, ErrorAnalysisType
from src.utils.validation import validate_model_config, validate_batch_config


def run_single_problem_demo(config_manager: dict) -> None:
    """
    Run a simple single-problem demonstration.
    
    Args:
        config_manager: Configuration dictionary
    """
    print("Running single problem demo...")
    
    # Initialize grader
    grader = MathOlympiadGrader(
        model=config_manager['model_name'],
        api_config=config_manager['api_config'],
        config_name=get_config_name_from_hydra(),
        remove_tags=config_manager['remove_tags'],
        full_config=config_manager  # Pass the processed config with schemas
    )
    
    # Simple test data
    problem = "Find all positive integers n such that 2^n + 1 is divisible by 3."
    student_solution = "Since 2 ≡ -1 (mod 3), we have 2^n ≡ (-1)^n (mod 3). For 2^n + 1 ≡ 0 (mod 3), we need (-1)^n + 1 ≡ 0 (mod 3), which means (-1)^n ≡ -1 (mod 3). This happens when n is odd."
    expert_solutions = [
        "We know that 2 ≡ -1 (mod 3). Therefore 2^n ≡ (-1)^n (mod 3). For 2^n + 1 ≡ 0 (mod 3), we need (-1)^n ≡ -1 (mod 3), which occurs exactly when n is odd.",
        "By Fermat's Little Theorem, 2^2 ≡ 1 (mod 3). So the powers of 2 modulo 3 cycle with period 2: 2^1 ≡ 2 ≡ -1, 2^2 ≡ 1, 2^3 ≡ -1, etc. For 2^n + 1 ≡ 0 (mod 3), we need 2^n ≡ -1 (mod 3), which happens when n is odd."
    ]
    
    try:
        # Run absolute grader workflow
        if any(wf['workflow'] == 'absolute_1_stage' for wf in config_manager['workflow_configs']):
            print("\n--- Running Absolute Grader ---")
            result = grader.run_absolute_grader(problem, student_solution)
            print(f"Result: {result}")
        
        # Run 3-stage workflow  
        if any(wf['workflow'] == '3_stage' for wf in config_manager['workflow_configs']):
            print("\n--- Running 3-Stage Workflow ---")
            result = grader.run_3stage_workflow(problem, student_solution, expert_solutions, reference_selection=ReferenceSelectionType.MOST_SIMILAR)
            print(f"Result: {result}")
        
        # Note: Error analysis workflow not included in demo as it requires tagged solutions
        if any(wf['workflow'] == 'error_analysis' for wf in config_manager['workflow_configs']):
            print("\n--- Error Analysis Workflow ---")
            print("Note: Error analysis workflow requires tagged solutions with error spans.")
            print("This workflow is available in batch processing mode with appropriate data.")
        
        print("\nDemo completed successfully!")
        
    except Exception as e:
        print(f"Error during demo: {e}")


def run_batch_processing(config_manager: dict, cfg: DictConfig) -> None:
    """
    Run full batch processing with data loading and comprehensive grading.
    
    Args:
        config_manager: Configuration dictionary
        cfg: Hydra configuration object
    """
    print("Running batch processing...")
    
    # Determine PysonDB path - use input path if processing PysonDB, otherwise use output config
    input_config = config_manager['input_config']
    if input_config.get('type') == 'pysondb':
        # When processing PysonDB input, use the same file for caching to avoid loading extra files
        pysondb_path = input_config.get('path', 'intermediate_results.json')
    else:
        # For other input types, use the configured output path
        pysondb_path = config_manager['output_config'].get('pysondb_path', 'intermediate_results.json')
    
    # Initialize services with shared PysonDB path
    enable_tag_validation = config_manager.get('enable_tag_validation', True)
    data_service = DataLoaderService(pysondb_path, enable_tag_validation)
    pysondb_manager = data_service.pysondb_manager  # Reuse the same manager
    
    # Load problems
    try:
        if input_config['type'] == 'json':
            problems = data_service.load_data(input_config['path'], 'json')
        elif input_config['type'] == 'directory':
            problems = data_service.load_data(input_config['path'], 'directory')
        elif input_config['type'] == 'pysondb':
            problems = data_service.load_data(input_config['path'], 'pysondb')
        elif input_config['type'] == 'excel':
            use_mongo = input_config.get('use_mongo', True)
            if use_mongo:
                problems = data_service.load_data(input_config['path'], 'excel_mongo')
            else:
                problems = data_service.load_data(input_config['path'], 'excel')
        elif input_config['type'] == 'excel_mongo':
            # Explicit Excel + MongoDB integration (your original functionality)
            problems = data_service.process_excel_file(input_config['path'])
        else:
            raise ValueError(f"Unsupported input type: {input_config['type']}")
    except Exception as e:
        print(f"Error loading problems: {e}")
        return
    
    # Filter and limit problems (implement these as utility functions)
    if input_config.get('problem_ids'):
        filtered_problems = []
        problem_ids = input_config['problem_ids']
        for problem in problems:
            if problem.problem_id in problem_ids:
                filtered_problems.append(problem)
        problems = filtered_problems
    
    if input_config.get('max_problems', -1) > 0:
        problems = problems[:input_config['max_problems']]
    
    print(f"Loaded {len(problems)} problems for processing")
    
    # Validate batch configuration
    workflow_configs = config_manager['workflow_configs']
    enable_tag_validation = config_manager.get('enable_tag_validation', True)
    is_valid, errors = validate_batch_config(problems, workflow_configs, enable_tag_validation)
    if not is_valid:
        print(f"Batch configuration validation failed:")
        for error in errors:
            print(f"  - {error}")
        return
    
    # Initialize grader
    grader = MathOlympiadGrader(
        model=config_manager['model_name'],
        cache_stages=config_manager['cache_enabled'],
        pysondb_manager=pysondb_manager,
        remove_tags=config_manager['remove_tags'],
        api_config=config_manager['api_config'],
        config_name=get_config_name_from_hydra(),
        full_config=config_manager,  # Pass the original, complete Hydra cfg object
        enable_tag_validation=enable_tag_validation
    )
    
    # Process problems
    total_processed = 0
    total_successful = 0
    
    for problem in problems:
        print(f"\nProcessing problem: {problem.problem_id}")
        grader.current_problem_id = problem.problem_id
        
        # Check if problem has any student solutions
        if not problem.student_solutions:
            print(f"  Skipped - No student solutions available")
            continue
        
        print(f"  Found {len(problem.student_solutions)} student solution(s): {list(problem.student_solutions.keys())}")
        
        # Process each student solution
        for student_id, student_solution in problem.student_solutions.items():
            print(f"\n  Processing Student {student_id}:")
            
            # Get student-specific metadata
            student_metadata = problem.student_metadata.get(student_id, {})
            
            problem_results = []
            
            for workflow_config in workflow_configs:
                try:
                    workflow_type = workflow_config['workflow']
                    
                    if workflow_type == 'main_5_stage':
                        # Get grader type from config, default to FLEXIBLE for backward compatibility
                        grader_type = workflow_config.get('grader', GraderType.FLEXIBLE)
                        
                        result = grader.run_main_workflow(
                            problem.problem_statement,
                            student_solution,
                            problem.expert_solutions,
                            solution_analysis_type=SolutionAnalysisType[workflow_config.get('solution_analysis', 'PLAIN')],
                            rubric_design_type=RubricDesignType[workflow_config.get('rubric_design', 'PLAIN')],
                            grader_type=grader_type,
                            student_id=student_id
                        )
                    elif workflow_type == '3_stage':
                        # Get reference selection type from config, default to MOST_SIMILAR for backward compatibility
                        reference_selection = workflow_config.get('reference_selection', ReferenceSelectionType.MOST_SIMILAR)
                        
                        result = grader.run_3stage_workflow(
                            problem.problem_statement,
                            student_solution,
                            problem.expert_solutions,
                            reference_selection=reference_selection,
                            student_id=student_id
                        )
                    elif workflow_type == 'main_6_stage':
                        result = grader.run_6stage_workflow(
                            problem.problem_statement,
                            student_solution,
                            problem.expert_solutions,
                            solution_analysis_type=SolutionAnalysisType[workflow_config.get('solution_analysis', 'PLAIN')],
                            rubric_design_type=RubricDesignType[workflow_config.get('rubric_design', 'PLAIN')],
                            student_id=student_id
                        )
                    elif workflow_type == 'absolute_1_stage':
                        result = grader.run_absolute_grader(
                            problem.problem_statement,
                            student_solution,
                            student_id=student_id
                        )
                    elif workflow_type == 'error_analysis':
                        # Get analysis type from config, default to WITH_SCORE
                        analysis_type = workflow_config.get('analysis_type', ErrorAnalysisType.WITH_SCORE)
                        
                        # Check if student solution exists
                        if not student_solution:
                            print(f"    {workflow_type}: Skipped - No student solution available")
                            continue
                        
                        # Get final comments and correctness label from student metadata
                        final_comments = student_metadata.get('final_comments', '')
                        correctness_label = student_metadata.get('correctness', None)
                        
                        result = grader.run_error_analysis_workflow(
                            problem.problem_statement,
                            student_solution,
                            final_comments=final_comments,
                            correctness_label=correctness_label,
                            analysis_type=analysis_type,
                            student_id=student_id
                        )
                    else:
                        print(f"    Unknown workflow type: {workflow_type}")
                        continue
                    
                    print(f"    {workflow_type}: Success")
                    total_successful += 1
                    
                except Exception as e:
                    print(f"    {workflow_type}: Error - {e}")
        
        total_processed += 1
    
    print(f"\nBatch processing completed!")
    print(f"Problems processed: {total_processed}")
    print(f"Successful workflows: {total_successful}")
    
    # Print database statistics
    stats = pysondb_manager.get_statistics()
    print(f"Database statistics: {stats}")


@hydra.main(version_base=None, config_path="../config", config_name="grading")
def main(cfg: DictConfig) -> None:
    """
    Main function using Hydra for configuration.
    
    Args:
        cfg: Hydra configuration object
    """
    print("Agentic Grader - Math Olympiad Solution Evaluation")
    print("=" * 60)
    
    # Print configuration
    print("Configuration:")
    print(OmegaConf.to_yaml(cfg))
    
    # Validate configuration
    config_errors = validate_hydra_config(cfg)
    if config_errors:
        print("Configuration validation failed:")
        for error in config_errors:
            print(f"  - {error}")
        return
    
    # Create configuration manager
    config_manager = create_config_manager(cfg)

    
    # Determine if we're running a demo or full batch processing
    input_config = config_manager['input_config']
    
    # Check if input file/directory exists and has content
    input_path = Path(input_config['path'])
    has_real_data = False
    
    if input_config['type'] == 'json' and input_path.exists():
        try:
            with open(input_path) as f:
                data = json.load(f)
            has_real_data = isinstance(data, list) and len(data) > 0
        except:
            pass
    elif input_config['type'] == 'directory' and input_path.exists():
        has_real_data = any(p.is_dir() for p in input_path.iterdir())
    elif input_config['type'] == 'pysondb' and input_path.exists():
        try:
            # Check file size and basic JSON structure without loading all data
            import json
            with open(input_path, 'r') as f:
                data = json.load(f)
            has_real_data = isinstance(data.get('data'), list) and len(data.get('data', [])) > 0
        except:
            pass
    
    if has_real_data:
        # Run full batch processing
        run_batch_processing(config_manager, cfg)
    else:
        # Run demo with synthetic data
        print(f"Input path {input_path} not found or empty, running demo mode...")
        run_single_problem_demo(config_manager)
    
    print("\nAgentic Grader execution completed!")


if __name__ == "__main__":
    main() 