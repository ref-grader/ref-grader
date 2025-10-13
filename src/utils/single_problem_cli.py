#!/usr/bin/env python3
"""
Single Problem Analysis CLI

Command-line utility for analyzing individual problem grading results.
Can be used as a standalone script or imported as a module.

Usage:
    python -m src.utils.single_problem_cli problem_6733857b52d7e82fe11d610e
    python -m src.utils.single_problem_cli problem_6733857b52d7e82fe11d610e --save report.txt
    python -m src.utils.single_problem_cli --list  # List available problems
"""

import argparse
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from analysis.single_problem_analyzer import SingleProblemAnalyzer


def list_available_problems(analyzer: SingleProblemAnalyzer, limit: int = 10):
    """List available problems in the database."""
    all_data = analyzer.database.getAll()
    
    if not all_data:
        print("❌ No problems found in database")
        return
    
    print(f"📋 Available Problems (showing first {limit}):")
    print("-" * 60)
    
    for i, doc in enumerate(all_data[:limit]):
        problem_id = doc.get('problem_id', 'Unknown ID')
        created_at = doc.get('created_at', 'Unknown')[:19]
        
        # Get human assessment if available
        problem_data = doc.get('problem_data', {})
        metadata = problem_data.get('metadata', {})
        correctness = metadata.get('correctness', 'Unknown')
        
        print(f"{i+1:2d}. {problem_id}")
        print(f"    Created: {created_at}")
        print(f"    Human Assessment: {correctness}")
        print()
    
    if len(all_data) > limit:
        print(f"... and {len(all_data) - limit} more problems")


def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="Analyze grading results for a single problem",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s problem_6733857b52d7e82fe11d610e
  %(prog)s problem_6733857b52d7e82fe11d610e --save analysis_report.txt
  %(prog)s --list
  %(prog)s --list --limit 20
        """
    )
    
    parser.add_argument(
        'problem_id',
        nargs='?',
        help='ID of the problem to analyze'
    )
    
    parser.add_argument(
        '--db-path',
        default='intermediate_results.json',
        help='Path to the PysonDB database file (default: intermediate_results.json)'
    )
    
    parser.add_argument(
        '--save',
        help='Save the analysis report to a file'
    )
    
    parser.add_argument(
        '--list',
        action='store_true',
        help='List available problems instead of analyzing'
    )
    
    parser.add_argument(
        '--limit',
        type=int,
        default=10,
        help='Limit number of problems shown when listing (default: 10)'
    )
    
    parser.add_argument(
        '--quiet',
        action='store_true',
        help='Suppress progress messages'
    )
    
    parser.add_argument(
        '--json',
        action='store_true',
        help='Output results in JSON format instead of formatted report'
    )
    
    args = parser.parse_args()
    
    # Initialize analyzer
    try:
        analyzer = SingleProblemAnalyzer(args.db_path)
    except Exception as e:
        print(f"❌ Error initializing analyzer: {e}")
        sys.exit(1)
    
    # Handle list mode
    if args.list:
        list_available_problems(analyzer, args.limit)
        return
    
    # Require problem_id if not listing
    if not args.problem_id:
        parser.error("problem_id is required unless using --list")
    
    # Perform analysis
    try:
        if args.json:
            # Return structured JSON data
            import json
            results = analyzer.analyze_problem(args.problem_id, verbose=not args.quiet)
            
            if 'error' in results:
                print(json.dumps(results, indent=2))
                sys.exit(1)
            
            output = json.dumps(results, indent=2, default=str)
            
            if args.save:
                with open(args.save, 'w') as f:
                    f.write(output)
                if not args.quiet:
                    print(f"✅ JSON results saved to {args.save}")
            else:
                print(output)
        
        else:
            # Generate formatted report
            report = analyzer.generate_report(args.problem_id, args.save)
            
            if report.startswith("❌"):
                print(report)
                sys.exit(1)
            
            if args.save:
                if not args.quiet:
                    print(f"✅ Report saved to {args.save}")
            else:
                print(report)
    
    except KeyboardInterrupt:
        print("\n🛑 Analysis interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error during analysis: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main() 