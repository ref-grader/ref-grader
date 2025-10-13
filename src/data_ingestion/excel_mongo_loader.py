"""
Excel + MongoDB Data Loader

Main orchestrator for Excel + MongoDB data loading functionality.
Uses existing utilities from the utils package.
"""

import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path
import logging

from ..data_structures.problem import ProblemData
from ..storage.cache_manager import PysonDBManager
from ..utils.tag_processing import validate_error_tags, process_solution_tags
from .excel_processor import ExcelProcessor
from .mongo_client import MongoDataFetcher
from .statistics import StatisticsCalculator

logger = logging.getLogger(__name__)


class ExcelMongoDataLoader:
    """
    Main data loader for Excel + MongoDB integration.
    
    Orchestrates Excel processing, MongoDB fetching, tag validation,
    and statistics calculation using existing utilities.
    """
    
    def __init__(self, pysondb_path: str = "intermediate_results.json", enable_tag_validation: bool = True):
        """
        Initialize the Excel + MongoDB data loader.
        
        Args:
            pysondb_path: Path to PysonDB database file
            enable_tag_validation: Whether to validate error tag syntax
        """
        self.pysondb_path = pysondb_path
        self.enable_tag_validation = enable_tag_validation
        self.pysondb_manager = PysonDBManager(pysondb_path)
        
        # Initialize components
        self.excel_processor = ExcelProcessor()
        self.mongo_fetcher = MongoDataFetcher()
        self.statistics_calculator = StatisticsCalculator(self.pysondb_manager)
        
        # Track processing state
        self.loaded_problems = []
        self.processing_summary = {}
        
        logger.info("ExcelMongoDataLoader initialized")
    
    def process_excel_file(self, excel_file_path: str, batch_name: str = None) -> List[ProblemData]:
        """
        Process Excel file and create ProblemData objects with MongoDB integration.
        
        Args:
            excel_file_path: Path to Excel file
            batch_name: Optional batch name for tracking
            
        Returns:
            List of ProblemData objects
            
        Raises:
            Exception: If MongoDB is not available or Excel processing fails
        """
        if batch_name is None:
            batch_name = f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        logger.info(f"Processing Excel file: {excel_file_path}")
        logger.info(f"Batch name: {batch_name}")
        
        # Check MongoDB availability
        if not self.mongo_fetcher.is_available():
            raise Exception("MongoDB connection is required for Excel + MongoDB processing")
        
        # Load and filter Excel data
        excel_df = self.excel_processor.load_excel_data(excel_file_path)
        
        # Get existing problem IDs to check for duplicates
        existing_problems = self.pysondb_manager.get_all_problems()
        existing_problem_ids = {problem.get('problem_id') for problem in existing_problems}
        logger.info(f"Found {len(existing_problem_ids)} existing problems in database")
        
        # Process each row
        problem_data_list = []
        successful_matches = 0
        failed_matches = 0
        duplicate_skipped = 0
        invalid_tag_urls = []
        
        print(f"\nProcessing {len(excel_df)} rows...")
        
        for index, row in excel_df.iterrows():
            url = row['url']
            print(f"Processing row {index + 1}/{len(excel_df)}: {url}")
            
            # Fetch MongoDB data
            mongo_doc = self.mongo_fetcher.fetch_problem_data(url)
            
            if mongo_doc:
                # Create problem ID to check for duplicates
                problem_id = f"problem_{mongo_doc.get('_id', 'unknown')}"
                
                # Check if problem already exists
                if problem_id in existing_problem_ids:
                    duplicate_skipped += 1
                    print(f"  ⚠ Found duplicate problem: {problem_id}, the data will be updated for this problem")
                
                # Create ProblemData object
                problem_data = self._create_problem_data(row, mongo_doc)
                problem_data_list.append(problem_data)
                successful_matches += 1
                
                # Check for invalid tag syntax using existing utils (if enabled)
                if self.enable_tag_validation:
                    is_valid_tags, tag_errors = validate_error_tags(problem_data.student_solution, validate_tags=self.enable_tag_validation)
                    if not is_valid_tags:
                        invalid_tag_urls.append(url)
                        logger.error(f"INVALID TAG SYNTAX - URL: {url}")
                        logger.error(f"  Problem ID: {problem_data.problem_id}")
                        logger.error(f"  Tag errors: {tag_errors}")
                        logger.error(f"  Please manually check this solution for proper error tag syntax")
                
                # Save to PysonDB immediately
                self.pysondb_manager.save_problem_data(
                    problem_data, 
                    [],  # Empty results list since this is just data loading
                    batch_name
                )
                
                # Add to existing IDs set to prevent duplicates within this batch
                existing_problem_ids.add(problem_id)
                
                print(f"  ✓ Created problem_data for {problem_data.problem_id}")
            else:
                failed_matches += 1
                print(f"  ✗ No MongoDB match found for {url}")
        
        # Store processing summary
        self.processing_summary = {
            'successful_matches': successful_matches,
            'failed_matches': failed_matches,
            'duplicate_skipped': duplicate_skipped,
            'invalid_tag_urls': invalid_tag_urls
        }
        
        # Print processing summary
        self.statistics_calculator.print_processing_summary(
            successful_matches, failed_matches, duplicate_skipped, invalid_tag_urls
        )
        
        self.loaded_problems = problem_data_list
        return problem_data_list
    
    def _create_problem_data(self, excel_row, mongo_doc: Dict[str, Any]) -> ProblemData:
        """
        Create ProblemData object from Excel row and MongoDB document.
        
        Args:
            excel_row: Row from Excel DataFrame
            mongo_doc: Document from MongoDB
            
        Returns:
            ProblemData object
        """
        # Extract problem statement from MongoDB
        problem_statement = mongo_doc.get('problem', '')
        
        # Get posts array as-is from MongoDB
        posts = mongo_doc.get('posts', [])
        
        # Validate LLM solution tags using existing utils (but keep original solution)
        llm_solution = excel_row['llm_solution']
        if self.enable_tag_validation:
            is_valid_tags, tag_errors = validate_error_tags(llm_solution, validate_tags=self.enable_tag_validation)
        else:
            is_valid_tags, tag_errors = True, []
        
        # Create metadata combining Excel and MongoDB data
        metadata = {
            'url': excel_row['url'],
            'mongo_id': str(mongo_doc.get('_id', '')),
            'tags': mongo_doc.get('tags', []),
            'has_final_answer': excel_row.get('has_final_answer', False),
            'correctness': excel_row.get('correctness', ''),
            'thought_tokens': excel_row.get('thought_tokens', ''),
            'final_comments': excel_row.get('final_comments', ''),
            'posts': posts,  # Save the posts array as-is
            'valid_tag_syntax': is_valid_tags,  # Store tag validation result
            'tag_errors': tag_errors if not is_valid_tags else []  # Store specific errors
        }
        
        # Add final answer data if available
        if excel_row.get('has_final_answer', False):
            metadata['real_final_answer'] = excel_row.get('real_final_answer', '')
            metadata['model_final_answer'] = excel_row.get('model_final_answer', '')
        
        # Create unique problem ID
        problem_id = f"problem_{mongo_doc.get('_id', 'unknown')}"
        
        # Create problem dict for from_dict migration
        problem_dict = {
            'problem_id': problem_id,
            'problem_statement': problem_statement,
            'student_solution': llm_solution,  # Keep original solution with tags
            'expert_solutions': posts,  # Use posts array directly
            'metadata': metadata
        }
        return ProblemData.from_dict(problem_dict)
    
    def get_processed_problems(self, batch_name: str = None) -> List[Dict[str, Any]]:
        """
        Get processed problems from PysonDB.
        
        Args:
            batch_name: Optional batch name filter
            
        Returns:
            List of problem documents from PysonDB
        """
        return self.statistics_calculator._get_problems(batch_name)
    
    def get_processing_statistics(self, batch_name: str = None) -> Dict[str, Any]:
        """
        Get statistics about processed data.
        
        Args:
            batch_name: Optional batch name filter
            
        Returns:
            Dictionary with processing statistics
        """
        return self.statistics_calculator.get_processing_statistics(batch_name)
    
    def export_processed_data(self, output_file: str, batch_name: str = None):
        """
        Export processed data to JSON file.
        
        Args:
            output_file: Path to output JSON file
            batch_name: Optional batch name filter
        """
        problems = self.get_processed_problems(batch_name)
        
        with open(output_file, 'w') as f:
            json.dump(problems, f, indent=2)
        
        logger.info(f"Exported {len(problems)} problems to {output_file}")
    
    def get_system_info(self) -> Dict[str, Any]:
        """
        Get information about system availability and configuration.
        
        Returns:
            Dictionary with system information
        """
        return {
            'excel_processor_available': self.excel_processor.pandas_available,
            'mongo_connection': self.mongo_fetcher.get_connection_info(),
            'pysondb_path': self.pysondb_path,
            'pysondb_exists': Path(self.pysondb_path).exists(),
            'components_initialized': True
        }
    
    def validate_setup(self) -> Dict[str, Any]:
        """
        Validate that all required components are properly set up.
        
        Returns:
            Dictionary with validation results
        """
        validation_results = {
            'excel_processor': self.excel_processor.pandas_available,
            'mongo_connection': self.mongo_fetcher.test_connection(),
            'pysondb_accessible': True,
            'overall_status': 'ready'
        }
        
        # Test PysonDB accessibility
        try:
            self.pysondb_manager.get_all_problems()
        except Exception as e:
            validation_results['pysondb_accessible'] = False
            validation_results['pysondb_error'] = str(e)
        
        # Determine overall status
        if not all([validation_results['excel_processor'], validation_results['mongo_connection'], 
                   validation_results['pysondb_accessible']]):
            validation_results['overall_status'] = 'issues_detected'
        
        return validation_results
    
    def get_last_processing_summary(self) -> Dict[str, Any]:
        """
        Get summary of the last processing operation.
        
        Returns:
            Dictionary with processing summary
        """
        return self.processing_summary.copy() if self.processing_summary else {}
    
    def clear_processing_state(self):
        """Clear the current processing state."""
        self.loaded_problems = []
        self.processing_summary = {}
        logger.info("Processing state cleared") 