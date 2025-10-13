"""
Excel Processor

Handles Excel file loading, multi-sheet processing, and data filtering.
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class ExcelProcessor:
    """Handles Excel file processing with multi-sheet support and data filtering."""
    
    def __init__(self):
        """Initialize the Excel processor."""
        try:
            import pandas as pd
            import openpyxl
            self.pandas_available = True
        except ImportError:
            self.pandas_available = False
            logger.warning("pandas and openpyxl not available. Excel processing will be disabled.")
    
    def load_excel_data(self, excel_file_path: str) -> pd.DataFrame:
        """
        Load and merge all sheets from Excel file, then filter incomplete rows.
        
        Args:
            excel_file_path: Path to the Excel file
            
        Returns:
            Filtered DataFrame with complete rows
            
        Raises:
            ImportError: If pandas is not available
            ValueError: If required columns are missing
        """
        if not self.pandas_available:
            raise ImportError("pandas is required for Excel support. Install with: pip install pandas openpyxl")
        
        logger.info(f"Loading Excel data from: {excel_file_path}")
        
        # Read all sheets from Excel file
        excel_file = pd.ExcelFile(excel_file_path)
        all_sheets = []
        
        for sheet_name in excel_file.sheet_names:
            logger.info(f"Reading sheet: {sheet_name}")
            sheet_df = pd.read_excel(excel_file, sheet_name=sheet_name)
            all_sheets.append(sheet_df)
        
        # Merge all sheets
        merged_df = pd.concat(all_sheets, ignore_index=True)
        logger.info(f"Merged {len(merged_df)} rows from {len(all_sheets)} sheets")
        
        # Filter and validate data
        filtered_df = self._filter_and_validate_data(merged_df)
        
        # Display summary of filtering
        self._print_filtering_summary(merged_df, filtered_df)
        
        return filtered_df
    
    def _filter_and_validate_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Filter and validate Excel data.
        
        Args:
            df: Raw DataFrame from Excel
            
        Returns:
            Filtered and validated DataFrame
        """
        # Check for required columns
        required_columns = ['url', 'llm_solution', 'has_final_answer', 'correctness']
        missing_columns = [col for col in required_columns if col not in df.columns]
        
        if missing_columns:
            raise ValueError(f"Missing required columns: {missing_columns}")
        
        # Filter rows where required columns are not NaN
        filtered_df = df.dropna(subset=required_columns)
        logger.info(f"After filtering required columns: {len(filtered_df)} rows")
        
        # Convert has_final_answer to boolean
        filtered_df = filtered_df.copy()
        filtered_df['has_final_answer'] = filtered_df['has_final_answer'].astype(bool)
        
        # Additional filtering for has_final_answer=True cases
        final_answer_mask = filtered_df['has_final_answer'] == True
        final_answer_rows = filtered_df[final_answer_mask]
        
        # For rows with has_final_answer=True, ensure real_final_answer and model_final_answer are not NaN
        if 'real_final_answer' in filtered_df.columns and 'model_final_answer' in filtered_df.columns:
            valid_final_answer_rows = final_answer_rows.dropna(subset=['real_final_answer', 'model_final_answer'])
            logger.info(f"Rows with has_final_answer=True and complete final answers: {len(valid_final_answer_rows)}")
            
            # Combine valid final answer rows with rows where has_final_answer=False
            non_final_answer_rows = filtered_df[~final_answer_mask]
            final_filtered_df = pd.concat([valid_final_answer_rows, non_final_answer_rows], ignore_index=True)
        else:
            logger.warning("real_final_answer or model_final_answer columns not found, using basic filtering")
            final_filtered_df = filtered_df
        
        logger.info(f"Final filtered dataset: {len(final_filtered_df)} rows")
        return final_filtered_df
    
    def _print_filtering_summary(self, original_df: pd.DataFrame, filtered_df: pd.DataFrame):
        """Print summary of filtering process."""
        print("\n" + "="*60)
        print("DATA FILTERING SUMMARY")
        print("="*60)
        print(f"Original rows: {len(original_df)}")
        print(f"After filtering: {len(filtered_df)}")
        print(f"Rows removed: {len(original_df) - len(filtered_df)}")
        
        # Show distribution of has_final_answer
        if 'has_final_answer' in filtered_df.columns:
            final_answer_dist = filtered_df['has_final_answer'].value_counts()
            print(f"\nhas_final_answer distribution:")
            for value, count in final_answer_dist.items():
                print(f"  {value}: {count}")
        
        # Show sample of columns
        print(f"\nColumns in final dataset: {list(filtered_df.columns)}")
        print("="*60)
    
    def get_column_info(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Get information about DataFrame columns.
        
        Args:
            df: DataFrame to analyze
            
        Returns:
            Dictionary with column information
        """
        return {
            'total_columns': len(df.columns),
            'column_names': list(df.columns),
            'required_columns_present': all(col in df.columns for col in ['url', 'llm_solution', 'has_final_answer', 'correctness']),
            'optional_columns_present': {
                'real_final_answer': 'real_final_answer' in df.columns,
                'model_final_answer': 'model_final_answer' in df.columns,
                'thought_tokens': 'thought_tokens' in df.columns,
                'final_comments': 'final_comments' in df.columns
            }
        } 