"""
Statistics Calculator

Calculates and reports statistics on processed data.
"""

from typing import Dict, Any, List, Optional
import logging

logger = logging.getLogger(__name__)


class StatisticsCalculator:
    """Calculates statistics on processed data."""
    
    def __init__(self, pysondb_manager):
        """
        Initialize the statistics calculator.
        
        Args:
            pysondb_manager: PysonDB manager instance
        """
        self.pysondb_manager = pysondb_manager
    
    def get_processing_statistics(self, batch_name: str = None) -> Dict[str, Any]:
        """
        Get statistics about processed data.
        
        Args:
            batch_name: Optional batch name filter
            
        Returns:
            Dictionary with processing statistics
        """
        problems = self._get_problems(batch_name)
        
        if not problems:
            return {"total_problems": 0}
        
        # Calculate basic statistics
        total_problems = len(problems)
        problems_with_final_answer = sum(
            1 for p in problems 
            if p.get('problem_data', {}).get('metadata', {}).get('has_final_answer', False)
        )
        
        # Count correctness distribution
        correctness_counts = {}
        for problem in problems:
            correctness = problem.get('problem_data', {}).get('metadata', {}).get('correctness', '')
            if correctness:
                correctness_counts[correctness] = correctness_counts.get(correctness, 0) + 1
        
        # Count tags
        all_tags = []
        for problem in problems:
            tags = problem.get('problem_data', {}).get('metadata', {}).get('tags', [])
            if isinstance(tags, list):
                all_tags.extend(tags)
        
        tag_counts = {}
        for tag in all_tags:
            tag_counts[tag] = tag_counts.get(tag, 0) + 1
        
        # Count problems with valid/invalid tag syntax
        valid_tag_syntax_count = sum(
            1 for p in problems 
            if p.get('problem_data', {}).get('metadata', {}).get('valid_tag_syntax', True)
        )
        
        return {
            "total_problems": total_problems,
            "problems_with_final_answer": problems_with_final_answer,
            "problems_without_final_answer": total_problems - problems_with_final_answer,
            "correctness_distribution": correctness_counts,
            "top_tags": dict(sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:10]),
            "valid_tag_syntax_count": valid_tag_syntax_count,
            "invalid_tag_syntax_count": total_problems - valid_tag_syntax_count,
            "tag_syntax_success_rate": (valid_tag_syntax_count / total_problems) * 100 if total_problems > 0 else 0
        }
    
    def get_batch_statistics(self) -> Dict[str, Any]:
        """
        Get statistics about all batches.
        
        Returns:
            Dictionary with batch statistics
        """
        all_problems = self._get_problems()
        
        if not all_problems:
            return {"total_batches": 0, "total_problems": 0}
        
        # Group by batch
        batch_counts = {}
        for problem in all_problems:
            batch_name = problem.get('batch_timestamp', 'unknown')
            batch_counts[batch_name] = batch_counts.get(batch_name, 0) + 1
        
        # Calculate batch statistics
        total_batches = len(batch_counts)
        avg_problems_per_batch = sum(batch_counts.values()) / total_batches if total_batches > 0 else 0
        
        return {
            "total_batches": total_batches,
            "total_problems": len(all_problems),
            "avg_problems_per_batch": avg_problems_per_batch,
            "batch_distribution": dict(sorted(batch_counts.items(), key=lambda x: x[1], reverse=True)),
            "largest_batch": max(batch_counts.items(), key=lambda x: x[1]) if batch_counts else None,
            "smallest_batch": min(batch_counts.items(), key=lambda x: x[1]) if batch_counts else None
        }
    
    def get_processing_summary(self, successful_matches: int, failed_matches: int, 
                             duplicate_skipped: int, invalid_tag_urls: List[str]) -> Dict[str, Any]:
        """
        Get a summary of processing results.
        
        Args:
            successful_matches: Number of successful matches
            failed_matches: Number of failed matches
            duplicate_skipped: Number of duplicates skipped
            invalid_tag_urls: List of URLs with invalid tags
            
        Returns:
            Dictionary with processing summary
        """
        total_processed = successful_matches + failed_matches + duplicate_skipped
        
        return {
            "total_processed": total_processed,
            "successful_matches": successful_matches,
            "failed_matches": failed_matches,
            "duplicate_skipped": duplicate_skipped,
            "invalid_tag_count": len(invalid_tag_urls),
            "invalid_tag_urls": invalid_tag_urls,
            "success_rate": (successful_matches / total_processed) * 100 if total_processed > 0 else 0,
            "match_rate": (successful_matches / (successful_matches + failed_matches)) * 100 if (successful_matches + failed_matches) > 0 else 0
        }
    
    def print_processing_statistics(self, batch_name: str = None):
        """
        Print formatted processing statistics.
        
        Args:
            batch_name: Optional batch name filter
        """
        stats = self.get_processing_statistics(batch_name)
        
        print("\n" + "="*60)
        print("PROCESSING STATISTICS")
        print("="*60)
        print(f"Total problems: {stats['total_problems']}")
        print(f"With final answer: {stats['problems_with_final_answer']}")
        print(f"Without final answer: {stats['problems_without_final_answer']}")
        
        if stats['correctness_distribution']:
            print(f"\nCorrectness distribution:")
            for correctness, count in stats['correctness_distribution'].items():
                print(f"  {correctness}: {count}")
        
        if stats['top_tags']:
            print(f"\nTop tags:")
            for tag, count in stats['top_tags'].items():
                print(f"  {tag}: {count}")
        
        print(f"\nTag syntax validation:")
        print(f"  Valid: {stats['valid_tag_syntax_count']}")
        print(f"  Invalid: {stats['invalid_tag_syntax_count']}")
        print(f"  Success rate: {stats['tag_syntax_success_rate']:.1f}%")
        
        print("="*60)
    
    def print_processing_summary(self, successful_matches: int, failed_matches: int, 
                               duplicate_skipped: int, invalid_tag_urls: List[str]):
        """
        Print formatted processing summary.
        
        Args:
            successful_matches: Number of successful matches
            failed_matches: Number of failed matches
            duplicate_skipped: Number of duplicates skipped
            invalid_tag_urls: List of URLs with invalid tags
        """
        summary = self.get_processing_summary(successful_matches, failed_matches, 
                                            duplicate_skipped, invalid_tag_urls)
        
        print(f"\nProcessing complete:")
        print(f"  Successful matches: {summary['successful_matches']}")
        print(f"  Failed matches: {summary['failed_matches']}")
        print(f"  Duplicates skipped: {summary['duplicate_skipped']}")
        print(f"  Success rate: {summary['success_rate']:.1f}%")
        print(f"  Match rate: {summary['match_rate']:.1f}%")
        
        # Report invalid tag syntax
        if invalid_tag_urls:
            print(f"\n{'='*60}")
            print(f"INVALID TAG SYNTAX DETECTED")
            print(f"{'='*60}")
            print(f"The following URLs have invalid error tag syntax:")
            for url in invalid_tag_urls:
                print(f"  - {url}")
            print(f"Total problems with invalid tags: {len(invalid_tag_urls)}")
            print(f"Please check these manually.")
            print(f"Check the logs for detailed error messages.")
            print(f"{'='*60}")
    
    def _get_problems(self, batch_name: str = None) -> List[Dict[str, Any]]:
        """
        Get problems from PysonDB.
        
        Args:
            batch_name: Optional batch name filter
            
        Returns:
            List of problem documents
        """
        try:
            if batch_name:
                return self.pysondb_manager.get_problems_by_batch(batch_name)
            else:
                return self.pysondb_manager.get_all_problems()
        except Exception as e:
            logger.error(f"Error getting problems from database: {e}")
            return []
    
    def export_statistics(self, output_file: str, batch_name: str = None):
        """
        Export statistics to a JSON file.
        
        Args:
            output_file: Path to output JSON file
            batch_name: Optional batch name filter
        """
        import json
        
        stats = {
            "processing_statistics": self.get_processing_statistics(batch_name),
            "batch_statistics": self.get_batch_statistics(),
            "export_timestamp": __import__('datetime').datetime.now().isoformat()
        }
        
        with open(output_file, 'w') as f:
            json.dump(stats, f, indent=2)
        
        logger.info(f"Statistics exported to {output_file}") 