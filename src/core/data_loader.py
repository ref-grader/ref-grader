"""
Data Loader Service

Main service for loading data from various sources including JSON, directories, 
PysonDB, and Excel + MongoDB integration.
"""

import json
import os
from pathlib import Path
from typing import List, Dict, Any, Optional, Union
import logging

from ..data_structures.problem import ProblemData
from ..storage.cache_manager import PysonDBManager
from ..data_ingestion import ExcelMongoDataLoader

logger = logging.getLogger(__name__)


class DataLoaderService:
    """
    Main service for loading problem data from various sources.
    
    Supports:
    - JSON files
    - Directory structures
    - PysonDB databases
    - Excel + MongoDB integration
    """
    
    def __init__(self, pysondb_path: str = "intermediate_results.json", enable_tag_validation: bool = True):
        """
        Initialize the data loader service.
        
        Args:
            pysondb_path: Path to PysonDB database file
            enable_tag_validation: Whether to validate error tag syntax
        """
        self.pysondb_path = pysondb_path
        self.enable_tag_validation = enable_tag_validation
        self.pysondb_manager = PysonDBManager(pysondb_path)
        self.excel_mongo_loader = ExcelMongoDataLoader(pysondb_path, enable_tag_validation)
        
        logger.info("DataLoaderService initialized")
    
    def load_data(self, source: str, source_type: str = "auto") -> List[ProblemData]:
        """
        Load problem data from various sources.
        
        Args:
            source: Path to data source
            source_type: Type of source ('json', 'directory', 'pysondb', 'excel', 'excel_mongo', 'auto')
            
        Returns:
            List of ProblemData objects
        """
        # Auto-detect source type if not specified
        if source_type == "auto":
            source_type = self._detect_source_type(source)
        
        logger.info(f"Loading data from {source} (type: {source_type})")
        
        if source_type == "json":
            return self._load_from_json(source)
        elif source_type == "directory":
            return self._load_from_directory(source)
        elif source_type == "pysondb":
            return self._load_from_pysondb(source)
        elif source_type == "excel":
            return self._load_from_excel(source)
        elif source_type == "excel_mongo":
            return self._load_from_excel_mongo(source)
        else:
            raise ValueError(f"Unsupported source type: {source_type}")
    
    def _detect_source_type(self, source: str) -> str:
        """Auto-detect the source type based on file extension and content."""
        source_path = Path(source)
        
        if source_path.is_dir():
            return "directory"
        elif source_path.suffix.lower() in ['.xlsx', '.xls']:
            return "excel_mongo"  # Default to Excel + MongoDB for Excel files
        elif source_path.suffix.lower() == '.json':
            # Check if it's a PysonDB file by looking for PysonDB structure
            try:
                with open(source, 'r') as f:
                    data = json.load(f)
                    if isinstance(data, dict) and 'data' in data:
                        return "pysondb"
                    else:
                        return "json"
            except:
                return "json"
        else:
            return "json"  # Default fallback
    
    def _load_from_json(self, json_file: str) -> List[ProblemData]:
        """Load data from JSON file."""
        with open(json_file, 'r') as f:
            data = json.load(f)
        
        problems = []
        for item in data:
            # Use from_dict to handle old/new format migration
            problem = ProblemData.from_dict(item)
            problems.append(problem)
        
        logger.info(f"Loaded {len(problems)} problems from JSON")
        return problems
    
    def _load_from_directory(self, directory: str) -> List[ProblemData]:
        """Load data from directory structure."""
        problems = []
        directory_path = Path(directory)
        
        for problem_dir in directory_path.iterdir():
            if problem_dir.is_dir():
                problem_data = self._load_problem_from_directory(problem_dir)
                if problem_data:
                    problems.append(problem_data)
        
        logger.info(f"Loaded {len(problems)} problems from directory")
        return problems
    
    def _load_problem_from_directory(self, problem_dir: Path) -> Optional[ProblemData]:
        """Load a single problem from a directory structure."""
        try:
            # Expected structure: problem_id/problem.txt, student_solution.txt, expert_solutions/
            problem_file = problem_dir / "problem.txt"
            student_file = problem_dir / "student_solution.txt"
            expert_dir = problem_dir / "expert_solutions"
            
            if not (problem_file.exists() and student_file.exists()):
                logger.warning(f"Missing required files in {problem_dir}")
                return None
            
            # Read problem statement
            problem_statement = problem_file.read_text(encoding='utf-8')
            
            # Read student solution
            student_solution = student_file.read_text(encoding='utf-8')
            
            # Read expert solutions
            expert_solutions = []
            if expert_dir.exists():
                for expert_file in expert_dir.glob("*.txt"):
                    expert_solutions.append(expert_file.read_text(encoding='utf-8'))
            
            # Create problem data using new format
            problem_dict = {
                "problem_id": problem_dir.name,
                "problem_statement": problem_statement,
                "student_solution": student_solution,  # Will be migrated by from_dict
                "expert_solutions": expert_solutions,
                "metadata": {"source_directory": str(problem_dir)}
            }
            return ProblemData.from_dict(problem_dict)
            
        except Exception as e:
            logger.error(f"Error loading problem from {problem_dir}: {e}")
            return None
    
    def _load_from_pysondb(self, pysondb_file: str) -> List[ProblemData]:
        """Load data from PysonDB file."""
        pysondb_manager = PysonDBManager(pysondb_file)
        problems_data = pysondb_manager.get_all_problems()
        
        problems = []
        for problem_doc in problems_data:
            # Handle nested structure from PysonDB
            if 'problem_data' in problem_doc:
                problem_data = problem_doc['problem_data']
            else:
                problem_data = problem_doc
            
            # Extract expert solutions properly
            expert_solutions = problem_data.get('expert_solutions', [])
            
            # Handle case where expert_solutions contains dictionaries
            processed_expert_solutions = []
            for solution in expert_solutions:
                if isinstance(solution, dict):
                    # Extract the text field from the dictionary
                    solution_text = solution.get('text', '')
                    if solution_text and solution.get('ai_is_relevant', False):
                        processed_expert_solutions.append(solution_text)
                elif isinstance(solution, str):
                    # Already a string, use as-is
                    processed_expert_solutions.append(solution)
                else:
                    # Convert to string as fallback
                    processed_expert_solutions.append(str(solution))
            
            # Ensure we have at least one expert solution to satisfy validation
            if not processed_expert_solutions:
                processed_expert_solutions = ["No expert solution available"]
            
            # Create problem dict for from_dict migration
            # Handle both old format (student_solution, metadata) and new format (student_solutions, problem_metadata, student_metadata)
            if 'student_solutions' in problem_data:
                # New format - use directly
                problem_dict = {
                    'problem_id': problem_data.get('problem_id', f"problem_{len(problems)}"),
                    'problem_statement': problem_data.get('problem_statement', ''),
                    'expert_solutions': processed_expert_solutions,
                    'student_solutions': problem_data.get('student_solutions', {}),
                    'problem_metadata': problem_data.get('problem_metadata', {}),
                    'student_metadata': problem_data.get('student_metadata', {})
                }
            else:
                # Old format - migrate via from_dict
                problem_dict = {
                    'problem_id': problem_data.get('problem_id', f"problem_{len(problems)}"),
                    'problem_statement': problem_data.get('problem_statement', ''),
                    'student_solution': problem_data.get('student_solution', ''),
                    'expert_solutions': processed_expert_solutions,
                    'metadata': problem_data.get('metadata', {})
                }
            problem = ProblemData.from_dict(problem_dict)
            problems.append(problem)
        
        logger.info(f"Loaded {len(problems)} problems from PysonDB")
        return problems
    
    def _load_from_excel(self, excel_file: str) -> List[ProblemData]:
        """Load data from Excel file (without MongoDB integration)."""
        # For now, redirect to Excel + MongoDB loader
        # This could be extended to support Excel-only loading in the future
        return self._load_from_excel_mongo(excel_file)
    
    def _load_from_excel_mongo(self, excel_file: str) -> List[ProblemData]:
        """Load data from Excel file with MongoDB integration."""
        return self.excel_mongo_loader.process_excel_file(excel_file)
    
    def process_excel_file(self, excel_file_path: str, batch_name: str = None) -> List[ProblemData]:
        """
        Process Excel file with MongoDB integration.
        
        This method provides direct access to Excel + MongoDB functionality
        while maintaining the same interface as the original implementation.
        
        Args:
            excel_file_path: Path to Excel file
            batch_name: Optional batch name for tracking
            
        Returns:
            List of ProblemData objects
        """
        return self.excel_mongo_loader.process_excel_file(excel_file_path, batch_name)
    
    def get_processing_statistics(self, batch_name: str = None) -> Dict[str, Any]:
        """Get statistics about processed data."""
        return self.excel_mongo_loader.get_processing_statistics(batch_name)
    
    def export_processed_data(self, output_file: str, batch_name: str = None):
        """Export processed data to JSON file."""
        return self.excel_mongo_loader.export_processed_data(output_file, batch_name)
    
    def validate_setup(self) -> Dict[str, Any]:
        """Validate that all required components are properly set up."""
        return self.excel_mongo_loader.validate_setup()
    
    def get_system_info(self) -> Dict[str, Any]:
        """Get information about system availability and configuration."""
        return self.excel_mongo_loader.get_system_info() 