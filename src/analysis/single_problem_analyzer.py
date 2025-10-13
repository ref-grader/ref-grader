"""
Single Problem Analysis Utility

This module provides utilities for analyzing grading results for individual problems,
including detailed breakdowns of scores, milestone analysis, error identification,
and comparison with human assessments.
"""

import json
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path
from pysondb import db


class SingleProblemAnalyzer:
    """
    Analyzer for detailed analysis of grading results for a single problem.
    
    Provides comprehensive analysis including:
    - Grading results extraction and comparison
    - Milestone-by-milestone breakdown
    - Error analysis integration
    - Human assessment comparison
    - Detailed reporting
    - Intermediate stage analysis
    - Enhanced metadata extraction
    """
    
    def __init__(self, db_path: str = "intermediate_results.json"):
        """
        Initialize the analyzer.
        
        Args:
            db_path: Path to the PysonDB database file
        """
        self.db_path = db_path
        self.database = db.getDb(db_path)
        
        # Human correctness to numerical score mapping
        self.correctness_mapping = {
            'Correct': 6,
            'Almost Correct': 4,
            'Some Correct Information': 2,
            'Incorrect': 0
        }
    
    def load_problem_data(self, problem_id: str) -> Optional[Dict]:
        """
        Load data for a specific problem.
        
        Args:
            problem_id: ID of the problem to analyze
            
        Returns:
            Problem data dictionary or None if not found
        """
        all_data = self.database.getAll()
        
        for doc in all_data:
            if doc.get('problem_id') == problem_id:
                return doc
        
        return None
    
    def get_problem_overview(self, problem_data: Dict) -> Dict[str, Any]:
        """
        Extract comprehensive problem information and metadata.
        
        Args:
            problem_data: Problem data dictionary
            
        Returns:
            Dictionary with detailed problem overview information
        """
        problem_info = problem_data.get('problem_data', {})
        metadata = problem_info.get('metadata', {})
        
        human_correctness = metadata.get('correctness', 'Unknown')
        human_score = self.correctness_mapping.get(human_correctness.strip(), -1)
        
        # Enhanced metadata extraction
        enhanced_metadata = {
            'url': metadata.get('url', 'N/A'),
            'tags_valid': metadata.get('tags_valid', 'N/A'),
            'has_final_answer': metadata.get('has_final_answer', False),
            'real_final_answer': metadata.get('real_final_answer', ''),
            'model_final_answer': metadata.get('model_final_answer', ''),
            'tag_errors': metadata.get('tag_errors', []),
            'olympiad_level': metadata.get('olympiad_level', 'Unknown'),
            'problem_source': metadata.get('problem_source', 'Unknown'),
            'difficulty_rating': metadata.get('difficulty_rating', 'Unknown'),
            'topics': metadata.get('topics', []),
            'year': metadata.get('year', 'Unknown')
        }
        
        return {
            'problem_id': problem_data.get('problem_id', 'Unknown'),
            'human_correctness': human_correctness,
            'human_score': human_score,
            'student_solution_length': len(problem_info.get('student_solution', '')),
            'expert_solutions_count': len(problem_info.get('expert_solutions', [])),
            'problem_statement_length': len(problem_info.get('problem_statement', '')),
            'created_at': problem_data.get('created_at', 'Unknown'),
            'total_workflows': problem_data.get('total_workflows', 0),
            'successful_workflows': problem_data.get('successful_workflows', 0),
            'failed_workflows': problem_data.get('failed_workflows', 0),
            'batch_timestamp': problem_data.get('batch_timestamp', 'Unknown'),
            'enhanced_metadata': enhanced_metadata
        }
    
    def extract_intermediate_stages(self, problem_data: Dict) -> Dict[str, Dict]:
        """
        Extract detailed information about all intermediate stages.
        
        Args:
            problem_data: Problem data dictionary
            
        Returns:
            Dictionary with intermediate stage information
        """
        stage_cache = problem_data.get('stage_cache', {})
        intermediate_stages = {}
        
        for model_name, model_stages in stage_cache.items():
            intermediate_stages[model_name] = {}
            
            for stage_name, stage_data in model_stages.items():
                result = stage_data.get('result', {})
                
                stage_info = {
                    'stage_name': stage_name,
                    'created_at': stage_data.get('created_at', 'Unknown'),
                    'inputs_hash': stage_data.get('inputs_hash', 'Unknown'),
                    'stage_inputs': stage_data.get('stage_inputs', {}),
                    'result_type': type(result).__name__,
                    'result_size': len(str(result)) if result else 0
                }
                
                # Stage-specific analysis
                if stage_name.startswith('stage1'):
                    # Clustering stage
                    if isinstance(result, list):
                        stage_info['clusters_found'] = len(result)
                        stage_info['analysis'] = f"Found {len(result)} solution clusters"
                    else:
                        stage_info['analysis'] = "Clustering result format unexpected"
                        
                elif stage_name.startswith('stage2'):
                    # Matching stage
                    closest_rep_id = result.get('closest_rep_id', 'Unknown')
                    justification = result.get('justification', '')
                    stage_info['closest_representative'] = closest_rep_id
                    stage_info['justification_length'] = len(justification)
                    stage_info['analysis'] = f"Matched to representative: {closest_rep_id}"
                    
                elif 'stage3' in stage_name and not 'grade' in stage_name:
                    # Solution analysis stages
                    if isinstance(result, str):
                        stage_info['analysis_length'] = len(result)
                        stage_info['analysis'] = f"Generated {len(result)} character analysis"
                    else:
                        stage_info['analysis'] = "Analysis result format unexpected"
                        
                elif stage_name.startswith('stage4'):
                    # Rubric design stages
                    if isinstance(result, str):
                        stage_info['rubric_length'] = len(result)
                        stage_info['analysis'] = f"Generated {len(result)} character rubric"
                    else:
                        stage_info['analysis'] = "Rubric result format unexpected"
                        
                elif 'error_analysis' in stage_name:
                    # Error analysis stages
                    errors = result.get('identified_errors', [])
                    stage_info['errors_identified'] = len(errors)
                    stage_info['has_solution_structure'] = bool(result.get('solution_structure'))
                    stage_info['has_consistency_analysis'] = bool(result.get('cross_solution_consistency'))
                    stage_info['analysis'] = f"Identified {len(errors)} errors with detailed analysis"
                    
                elif 'grading' in stage_name:
                    # Grading stages
                    final_score = result.get('final_score', {})
                    if isinstance(final_score, dict):
                        points = final_score.get('points', 'N/A')
                        stage_info['score_awarded'] = points
                        stage_info['has_rationale'] = bool(final_score.get('rationale'))
                        stage_info['has_feedback'] = bool(result.get('constructive_feedback'))
                        stage_info['milestone_count'] = len(result.get('rubric_milestone_analysis', []))
                        stage_info['analysis'] = f"Awarded {points}/7 points with {stage_info['milestone_count']} milestones"
                    else:
                        stage_info['analysis'] = "Grading result format unexpected"
                
                else:
                    stage_info['analysis'] = f"Stage type: {stage_name}"
                
                intermediate_stages[model_name][stage_name] = stage_info
        
        return intermediate_stages
    
    def extract_grading_results(self, problem_data: Dict) -> Dict[str, Dict]:
        """
        Extract grading results from all available methods.
        
        Args:
            problem_data: Problem data dictionary
            
        Returns:
            Dictionary organized by model -> method -> results
        """
        stage_cache = problem_data.get('stage_cache', {})
        grading_results = {}
        
        for model_name, model_stages in stage_cache.items():
            grading_results[model_name] = {}
            
            # Find all grading stages - include all types of grading
            grading_stages = []
            for stage_name in model_stages.keys():
                # Include stage6 grading, stage5 grading, stage3 grading, absolute grading, and error analysis
                if any(pattern in stage_name for pattern in ['stage6_grading', 'stage5_', 'stage3_grade', 'absolute_grade', 'error_analysis']):
                    grading_stages.append(stage_name)
            
            for stage_name in grading_stages:
                stage_data = model_stages[stage_name]
                result = stage_data.get('result', {})
                
                # Extract method name from stage name
                method_name = self._extract_method_name(stage_name)
                
                # Handle different score locations based on workflow type
                score = 'N/A'
                rationale = ''
                
                if 'final_score' in result:
                    # 6-stage workflows
                    final_score_data = result.get('final_score', {})
                    if isinstance(final_score_data, dict):
                        score = final_score_data.get('points', 'N/A')
                        rationale = final_score_data.get('rationale', '')
                elif 'overall_assessment' in result:
                    # 3-stage, 5-stage, absolute, and error analysis workflows
                    overall = result.get('overall_assessment', {})
                    score = overall.get('score', overall.get('inferred_correctness_score', 'N/A'))
                    if 'inferred_label' in stage_name:
                        # For error analysis with label
                        score = overall.get('inferred_correctness_label', 'N/A')
                    rationale = overall.get('rationale', overall.get('comment', ''))
                
                grading_results[model_name][method_name] = {
                    'score': score,
                    'rationale': rationale,
                    'stage_name': stage_name,
                    'result': result,
                    'created_at': stage_data.get('created_at', 'Unknown'),
                    'inputs_hash': stage_data.get('inputs_hash', 'Unknown'),
                    'feedback_length': len(result.get('constructive_feedback', '')),
                    'milestone_count': len(result.get('rubric_milestone_analysis', [])),
                    'has_partial_credit_decisions': bool(result.get('partial_credit_decisions')),
                    'has_alternative_approach_eval': bool(result.get('alternative_approach_evaluation')),
                    'has_error_integration': bool(result.get('error_analysis_integration'))
                }
        
        return grading_results
    
    def _extract_method_name(self, stage_name: str) -> str:
        """Extract a human-readable method name from the stage name."""
        # 6-stage workflows
        if 'stage6_grading' in stage_name:
            if 'plain_milestone_based' in stage_name:
                return "6-Stage Plain+Milestone"
            elif 'plain_plain' in stage_name:
                return "6-Stage Plain+Plain"
            elif 'approachability_based_milestone_approachability_hybrid' in stage_name:
                return "6-Stage Approachability+Hybrid"
            elif 'difficulty_based' in stage_name:
                return "6-Stage Difficulty-Based"
            else:
                cleaned = stage_name.replace('stage6_grading_with_analysis_', '').replace('_no_tags', '')
                return "6-Stage " + cleaned.replace('_', ' ').title()
        
        # 5-stage workflows
        elif 'stage5_' in stage_name:
            if 'plain' in stage_name:
                return "5-Stage Plain"
            elif 'difficulty_based' in stage_name:
                return "5-Stage Difficulty-Based"
            elif 'approachability_based' in stage_name:
                return "5-Stage Approachability-Based"
            elif 'milestone_based' in stage_name and 'organized' in stage_name:
                return "5-Stage Milestone Organized"
            elif 'milestone_based' in stage_name and 'explicit_error' in stage_name:
                return "5-Stage Milestone Explicit Error"
            else:
                cleaned = stage_name.replace('stage5_', '').replace('_no_tags', '')
                return "5-Stage " + cleaned.replace('_', ' ').title()
        
        # 3-stage workflows
        elif 'stage3_grade' in stage_name:
            if 'random' in stage_name:
                return "3-Stage Random Reference"
            else:
                return "3-Stage Most Similar"
        
        # Absolute grader
        elif 'absolute_grade' in stage_name:
            return "Absolute Grader"
        
        # Error analysis
        elif 'error_analysis' in stage_name:
            if 'with_score' in stage_name:
                return "Error Analysis (Score)"
            elif 'inferred_label' in stage_name:
                return "Error Analysis (Label)"
            else:
                return "Error Analysis"
        
        else:
            # Fallback: clean up the stage name
            cleaned = stage_name.replace('_no_tags', '').replace('_with_tags', '')
            return cleaned.replace('_', ' ').title()
    
    def analyze_solution_content(self, problem_data: Dict) -> Dict[str, Any]:
        """
        Analyze the content of student and expert solutions.
        
        Args:
            problem_data: Problem data dictionary
            
        Returns:
            Dictionary with solution content analysis
        """
        problem_info = problem_data.get('problem_data', {})
        
        student_solution = problem_info.get('student_solution', '')
        expert_solutions = problem_info.get('expert_solutions', [])
        problem_statement = problem_info.get('problem_statement', '')
        
        # Basic text analysis
        analysis = {
            'student_solution': {
                'length': len(student_solution),
                'word_count': len(student_solution.split()) if student_solution else 0,
                'line_count': len(student_solution.split('\n')) if student_solution else 0,
                'has_mathematical_notation': any(char in student_solution for char in ['∠', '∆', '≡', '∈', '∴', '∵']),
                'has_latex': '$' in student_solution,
                'avg_sentence_length': 0
            },
            'expert_solutions': {
                'count': len(expert_solutions),
                'total_length': sum(len(str(sol)) for sol in expert_solutions),
                'avg_length': 0,
                'solution_types': []
            },
            'problem_statement': {
                'length': len(problem_statement),
                'word_count': len(problem_statement.split()) if problem_statement else 0,
                'has_diagram_reference': any(word in problem_statement.lower() for word in ['figure', 'diagram', 'circle', 'triangle']),
                'complexity_indicators': []
            }
        }
        
        # Calculate averages
        if analysis['student_solution']['word_count'] > 0:
            sentences = student_solution.split('.')
            analysis['student_solution']['avg_sentence_length'] = analysis['student_solution']['word_count'] / max(len(sentences), 1)
        
        if analysis['expert_solutions']['count'] > 0:
            analysis['expert_solutions']['avg_length'] = analysis['expert_solutions']['total_length'] / analysis['expert_solutions']['count']
        
        # Analyze expert solution types
        for sol in expert_solutions:
            if isinstance(sol, str):
                if 'proof' in sol.lower():
                    analysis['expert_solutions']['solution_types'].append('proof')
                elif 'construction' in sol.lower():
                    analysis['expert_solutions']['solution_types'].append('construction')
                else:
                    analysis['expert_solutions']['solution_types'].append('solution')
        
        # Problem complexity indicators
        complexity_words = ['prove', 'show', 'find', 'determine', 'construct', 'exists', 'for all']
        analysis['problem_statement']['complexity_indicators'] = [
            word for word in complexity_words if word in problem_statement.lower()
        ]
        
        return analysis
    
    def analyze_milestones(self, grading_results: Dict) -> Dict[str, Dict]:
        """
        Analyze milestone breakdowns for each grading method with enhanced details.
        
        Args:
            grading_results: Grading results from extract_grading_results
            
        Returns:
            Dictionary with enhanced milestone analysis for each method
        """
        milestone_analysis = {}
        
        for model_name, methods in grading_results.items():
            milestone_analysis[model_name] = {}
            
            for method_name, result_data in methods.items():
                result = result_data.get('result', {})
                milestones = result.get('rubric_milestone_analysis', [])
                
                if milestones:
                    total_possible = sum(m.get('points_possible', 0) for m in milestones)
                    total_awarded = sum(m.get('points_awarded', 0) for m in milestones)
                    
                    # Enhanced milestone analysis
                    milestone_details = []
                    error_impact_summary = {}
                    
                    for milestone in milestones:
                        points_possible = milestone.get('points_possible', 0)
                        points_awarded = milestone.get('points_awarded', 0)
                        errors = milestone.get('relevant_errors', [])
                        
                        milestone_info = {
                            'description': milestone.get('milestone_description', 'Unknown'),
                            'points_possible': points_possible,
                            'points_awarded': points_awarded,
                            'success_rate': points_awarded / points_possible if points_possible > 0 else 0,
                            'justification_length': len(milestone.get('justification', '')),
                            'affected_by_errors': errors,
                            'error_impact': milestone.get('error_impact', ''),
                            'fully_achieved': points_awarded == points_possible,
                            'partially_achieved': 0 < points_awarded < points_possible,
                            'not_achieved': points_awarded == 0
                        }
                        milestone_details.append(milestone_info)
                        
                        # Track error impacts
                        for error in errors:
                            if error not in error_impact_summary:
                                error_impact_summary[error] = {'milestones_affected': 0, 'points_lost': 0}
                            error_impact_summary[error]['milestones_affected'] += 1
                            error_impact_summary[error]['points_lost'] += (points_possible - points_awarded)
                    
                    milestone_analysis[model_name][method_name] = {
                        'milestones': milestone_details,
                        'total_possible': total_possible,
                        'total_awarded': total_awarded,
                        'efficiency': total_awarded / total_possible if total_possible > 0 else 0,
                        'milestones_count': len(milestones),
                        'fully_achieved_count': sum(1 for m in milestone_details if m['fully_achieved']),
                        'partially_achieved_count': sum(1 for m in milestone_details if m['partially_achieved']),
                        'not_achieved_count': sum(1 for m in milestone_details if m['not_achieved']),
                        'error_impact_summary': error_impact_summary,
                        'avg_justification_length': sum(m['justification_length'] for m in milestone_details) / len(milestone_details) if milestone_details else 0
                    }
        
        return milestone_analysis
    
    def extract_error_analysis(self, problem_data: Dict) -> Dict[str, Any]:
        """
        Extract comprehensive error analysis results if available.
        
        Args:
            problem_data: Problem data dictionary
            
        Returns:
            Dictionary with enhanced error analysis information
        """
        stage_cache = problem_data.get('stage_cache', {})
        error_analysis = {}
        
        for model_name, model_stages in stage_cache.items():
            if 'stage5_error_analysis_no_tags' in model_stages:
                error_result = model_stages['stage5_error_analysis_no_tags']['result']
                
                # Enhanced error analysis
                identified_errors = error_result.get('identified_errors', [])
                error_details = []
                severity_counts = {'CRITICAL': 0, 'MAJOR': 0, 'MINOR': 0, 'Unknown': 0}
                
                for error in identified_errors:
                    severity = error.get('severity', 'Unknown')
                    severity_counts[severity] += 1
                    
                    error_info = {
                        'error_id': error.get('error_id', 'Unknown'),
                        'description': error.get('description', ''),
                        'severity': severity,
                        'location': error.get('location', ''),
                        'description_length': len(error.get('description', '')),
                        'has_location': bool(error.get('location')),
                        'impact_assessment': error.get('impact_assessment', ''),
                        'correction_suggestion': error.get('correction_suggestion', '')
                    }
                    error_details.append(error_info)
                
                error_analysis[model_name] = {
                    'identified_errors': error_details,
                    'error_count': len(identified_errors),
                    'severity_counts': severity_counts,
                    'solution_structure': error_result.get('solution_structure', ''),
                    'solution_structure_length': len(error_result.get('solution_structure', '')),
                    'cross_solution_consistency': error_result.get('cross_solution_consistency', ''),
                    'consistency_analysis_length': len(error_result.get('cross_solution_consistency', '')),
                    'error_propagation': error_result.get('error_propagation', ''),
                    'propagation_analysis_length': len(error_result.get('error_propagation', '')),
                    'analysis_summary': error_result.get('analysis_summary', ''),
                    'summary_length': len(error_result.get('analysis_summary', '')),
                    'created_at': model_stages['stage5_error_analysis_no_tags'].get('created_at', 'Unknown'),
                    'has_comprehensive_analysis': all([
                        error_result.get('solution_structure'),
                        error_result.get('cross_solution_consistency'),
                        error_result.get('error_propagation'),
                        error_result.get('analysis_summary')
                    ])
                }
        
        return error_analysis
    
    def compare_with_human(self, grading_results: Dict, human_score: int) -> Dict[str, Dict]:
        """
        Compare model grading results with human assessment.
        
        Args:
            grading_results: Grading results from extract_grading_results
            human_score: Human assessment score (0-6 scale)
            
        Returns:
            Dictionary with comparison metrics for each method
        """
        comparison_results = {}
        
        for model_name, methods in grading_results.items():
            comparison_results[model_name] = {}
            
            for method_name, result_data in methods.items():
                model_score = result_data.get('score', 'N/A')
                
                if isinstance(model_score, (int, float)) and human_score >= 0:
                    # Convert model score (0-7) to human scale (0-6) for comparison
                    model_score_normalized = (model_score / 7) * 6
                    difference = abs(model_score_normalized - human_score)
                    
                    # Determine agreement level
                    if difference <= 1:
                        agreement = "Good"
                        agreement_symbol = "✓"
                    elif difference <= 2:
                        agreement = "Fair"
                        agreement_symbol = "⚠"
                    else:
                        agreement = "Poor"
                        agreement_symbol = "❌"
                    
                    comparison_results[model_name][method_name] = {
                        'model_score_raw': model_score,
                        'model_score_normalized': model_score_normalized,
                        'human_score': human_score,
                        'difference': difference,
                        'agreement': agreement,
                        'agreement_symbol': agreement_symbol,
                        'model_higher': model_score_normalized > human_score,
                        'model_lower': model_score_normalized < human_score,
                        'percent_difference': (difference / 6) * 100 if human_score >= 0 else 0
                    }
                else:
                    comparison_results[model_name][method_name] = {
                        'model_score_raw': model_score,
                        'model_score_normalized': 'N/A',
                        'human_score': human_score,
                        'difference': 'N/A',
                        'agreement': 'N/A',
                        'agreement_symbol': 'N/A',
                        'model_higher': False,
                        'model_lower': False,
                        'percent_difference': 'N/A'
                    }
        
        return comparison_results
    
    def generate_summary_statistics(self, grading_results: Dict, human_score: int) -> Dict[str, Any]:
        """
        Generate comprehensive summary statistics across all grading methods.
        
        Args:
            grading_results: Grading results from extract_grading_results
            human_score: Human assessment score
            
        Returns:
            Dictionary with enhanced summary statistics
        """
        all_scores = []
        method_count = 0
        feedback_lengths = []
        milestone_counts = []
        
        for model_name, methods in grading_results.items():
            for method_name, result_data in methods.items():
                score = result_data.get('score')
                if isinstance(score, (int, float)):
                    all_scores.append(score)
                    method_count += 1
                    feedback_lengths.append(result_data.get('feedback_length', 0))
                    milestone_counts.append(result_data.get('milestone_count', 0))
        
        if not all_scores:
            return {
                'total_methods': 0,
                'valid_scores': 0,
                'average_score': 'N/A',
                'best_score': 'N/A',
                'worst_score': 'N/A',
                'score_range': 'N/A',
                'human_comparison': 'N/A'
            }
        
        avg_score = sum(all_scores) / len(all_scores)
        best_score = max(all_scores)
        worst_score = min(all_scores)
        score_variance = sum((x - avg_score) ** 2 for x in all_scores) / len(all_scores)
        
        # Compare with human (convert to same scale)
        human_score_scaled = (human_score / 6) * 7 if human_score >= 0 else -1
        avg_difference = abs(avg_score - human_score_scaled) if human_score_scaled >= 0 else 'N/A'
        
        return {
            'total_methods': method_count,
            'valid_scores': len(all_scores),
            'average_score': avg_score,
            'best_score': best_score,
            'worst_score': worst_score,
            'score_range': best_score - worst_score,
            'score_variance': score_variance,
            'score_std_dev': score_variance ** 0.5,
            'human_score_original': human_score,
            'human_score_scaled': human_score_scaled,
            'average_difference': avg_difference,
            'avg_feedback_length': sum(feedback_lengths) / len(feedback_lengths) if feedback_lengths else 0,
            'avg_milestone_count': sum(milestone_counts) / len(milestone_counts) if milestone_counts else 0,
            'consensus_level': 'High' if score_variance < 1 else 'Medium' if score_variance < 4 else 'Low',
            'all_scores': all_scores
        }
    
    def generate_report(self, problem_id: str, save_to_file: Optional[str] = None) -> str:
        """
        Generate a comprehensive analysis report for a problem with enhanced details.
        
        Args:
            problem_id: ID of the problem to analyze
            save_to_file: Optional file path to save the report
            
        Returns:
            String containing the formatted report
        """
        problem_data = self.load_problem_data(problem_id)
        
        if not problem_data:
            return f"❌ No data found for problem {problem_id}"
        
        # Extract all analysis components
        overview = self.get_problem_overview(problem_data)
        grading_results = self.extract_grading_results(problem_data)
        milestone_analysis = self.analyze_milestones(grading_results)
        error_analysis = self.extract_error_analysis(problem_data)
        comparison = self.compare_with_human(grading_results, overview['human_score'])
        summary_stats = self.generate_summary_statistics(grading_results, overview['human_score'])
        intermediate_stages = self.extract_intermediate_stages(problem_data)
        solution_analysis = self.analyze_solution_content(problem_data)
        
        # Generate formatted report
        report_lines = [
            f"🔍 COMPREHENSIVE ANALYSIS FOR PROBLEM: {problem_id}",
            "=" * 80,
            "",
            "📋 PROBLEM OVERVIEW",
            "-" * 40,
            f"Human Assessment: {overview['human_correctness']} ({overview['human_score']}/6)",
            f"URL: {overview['enhanced_metadata']['url']}",
            f"Student Solution: {overview['student_solution_length']} characters",
            f"Expert Solutions: {overview['expert_solutions_count']} available",
            f"Problem Statement: {overview['problem_statement_length']} characters",
            f"Created: {overview['created_at']}",
            f"Batch: {overview['batch_timestamp']}",
            "",
            "🔧 ENHANCED METADATA",
            "-" * 40,
            f"Tags Valid: {overview['enhanced_metadata']['tags_valid']}",
            f"Has Final Answer: {overview['enhanced_metadata']['has_final_answer']}",
            f"Olympiad Level: {overview['enhanced_metadata']['olympiad_level']}",
            f"Year: {overview['enhanced_metadata']['year']}",
            f"Topics: {', '.join(overview['enhanced_metadata']['topics']) if overview['enhanced_metadata']['topics'] else 'None listed'}",
        ]
        
        # Add solution content analysis
        report_lines.extend([
            "",
            "📝 SOLUTION CONTENT ANALYSIS",
            "-" * 40,
            f"Student Solution Word Count: {solution_analysis['student_solution']['word_count']}",
            f"Average Sentence Length: {solution_analysis['student_solution']['avg_sentence_length']:.1f} words",
            f"Has Mathematical Notation: {solution_analysis['student_solution']['has_mathematical_notation']}",
            f"Has LaTeX: {solution_analysis['student_solution']['has_latex']}",
            f"Expert Solutions Average Length: {solution_analysis['expert_solutions']['avg_length']:.0f} characters",
            f"Problem Complexity Indicators: {', '.join(solution_analysis['problem_statement']['complexity_indicators'])}",
        ])
        
        # Add intermediate stages overview
        report_lines.extend([
            "",
            "⚙️ WORKFLOW STAGES OVERVIEW",
            "=" * 80
        ])
        
        for model_name, stages in intermediate_stages.items():
            report_lines.extend([
                f"\n🤖 Model: {model_name}",
                "-" * 50
            ])
            
            for stage_name, stage_info in stages.items():
                report_lines.extend([
                    f"\n🔧 {stage_name}",
                    f"   Created: {stage_info['created_at'][:19] if stage_info['created_at'] != 'Unknown' else 'Unknown'}",
                    f"   Result Size: {stage_info['result_size']} characters",
                    f"   Analysis: {stage_info['analysis']}"
                ])
        
        # Add grading results
        report_lines.extend([
            "",
            "🎯 GRADING RESULTS SUMMARY",
            "=" * 80
        ])
        
        for model_name, methods in grading_results.items():
            report_lines.extend([
                f"\n🤖 Model: {model_name}",
                "-" * 50
            ])
            
            for method_name, result_data in methods.items():
                score = result_data.get('score', 'N/A')
                rationale = result_data.get('rationale', '')[:200]
                
                report_lines.extend([
                    f"\n📊 {method_name}",
                    f"Score: {score}/7",
                    f"Feedback Length: {result_data.get('feedback_length', 0)} characters",
                    f"Milestones: {result_data.get('milestone_count', 0)}",
                    f"Has Error Integration: {result_data.get('has_error_integration', False)}",
                    f"Rationale: {rationale}{'...' if len(result_data.get('rationale', '')) > 200 else ''}"
                ])
                
                # Add comparison with human
                if model_name in comparison and method_name in comparison[model_name]:
                    comp = comparison[model_name][method_name]
                    if comp['agreement'] != 'N/A':
                        report_lines.append(
                            f"Compared to Human: {comp['model_score_normalized']:.1f}/6 - "
                            f"Diff: {comp['difference']:.1f} ({comp['percent_difference']:.1f}%) - {comp['agreement_symbol']} {comp['agreement']}"
                        )
        
        # Add detailed milestone analysis
        if milestone_analysis:
            report_lines.extend([
                "\n🏁 DETAILED MILESTONE ANALYSIS",
                "=" * 80
            ])
            
            for model_name, methods in milestone_analysis.items():
                for method_name, analysis in methods.items():
                    report_lines.extend([
                        f"\n📊 {method_name} ({model_name})",
                        "-" * 60,
                        f"Total Score: {analysis['total_awarded']}/{analysis['total_possible']} points ({analysis['efficiency']*100:.1f}%)",
                        f"Milestones: {analysis['fully_achieved_count']} fully achieved, {analysis['partially_achieved_count']} partial, {analysis['not_achieved_count']} failed",
                        f"Average Justification Length: {analysis['avg_justification_length']:.0f} characters"
                    ])
                    
                    if analysis['error_impact_summary']:
                        report_lines.append("\nError Impact Summary:")
                        for error_id, impact in analysis['error_impact_summary'].items():
                            report_lines.append(f"  {error_id}: Affected {impact['milestones_affected']} milestones, cost {impact['points_lost']} points")
        
        # Add error analysis
        if error_analysis:
            report_lines.extend([
                "\n🚨 COMPREHENSIVE ERROR ANALYSIS",
                "=" * 80
            ])
            
            for model_name, errors in error_analysis.items():
                report_lines.extend([
                    f"\n🤖 Model: {model_name}",
                    "-" * 50,
                    f"Errors Identified: {errors['error_count']}",
                    f"Severity Distribution: Critical: {errors['severity_counts']['CRITICAL']}, Major: {errors['severity_counts']['MAJOR']}, Minor: {errors['severity_counts']['MINOR']}",
                    f"Analysis Completeness: {'✓ Comprehensive' if errors['has_comprehensive_analysis'] else '⚠ Partial'}",
                    f"Total Analysis Length: {errors['summary_length'] + errors['solution_structure_length'] + errors['consistency_analysis_length'] + errors['propagation_analysis_length']} characters"
                ])
                
                identified_errors = errors.get('identified_errors', [])
                if identified_errors:
                    for error in identified_errors:
                        report_lines.extend([
                            f"\n❌ Error {error['error_id']} ({error['severity']})",
                            f"   Location: {error['location']}",
                            f"   Description: {error['description'][:300]}{'...' if len(error['description']) > 300 else ''}"
                        ])
                
                # Add analysis summary
                analysis_summary = errors.get('analysis_summary', '')
                if analysis_summary:
                    report_lines.extend([
                        "\n📝 Analysis Summary:",
                        f"{analysis_summary[:400]}{'...' if len(analysis_summary) > 400 else ''}"
                    ])
        
        # Add enhanced final summary
        report_lines.extend([
            "\n📋 COMPREHENSIVE SUMMARY",
            "=" * 80,
            f"Problem: {problem_id}",
            f"Human Assessment: {overview['human_correctness']} ({overview['human_score']}/6)",
            f"\nWorkflow Statistics:",
            f"  Total Stages Executed: {sum(len(stages) for stages in intermediate_stages.values())}",
            f"  Successful Workflows: {overview['successful_workflows']}/{overview['total_workflows']}",
            f"\nModel Performance:",
            f"  Total methods analyzed: {summary_stats['total_methods']}",
            f"  Valid scores: {summary_stats['valid_scores']}"
        ])
        
        if summary_stats['average_score'] != 'N/A':
            report_lines.extend([
                f"  Average score: {summary_stats['average_score']:.1f}/7 (σ={summary_stats['score_std_dev']:.1f})",
                f"  Score range: {summary_stats['worst_score']}-{summary_stats['best_score']}/7",
                f"  Consensus level: {summary_stats['consensus_level']}",
                f"  Average feedback length: {summary_stats['avg_feedback_length']:.0f} characters",
                f"  Average milestone count: {summary_stats['avg_milestone_count']:.1f}"
            ])
            
            if summary_stats['average_difference'] != 'N/A':
                avg_diff = summary_stats['average_difference']
                overall_agreement = "✓ Good" if avg_diff <= 1 else "⚠ Fair" if avg_diff <= 2 else "❌ Poor"
                report_lines.extend([
                    f"  Human baseline: {overview['human_score']}/6 (≈{summary_stats['human_score_scaled']:.1f}/7)",
                    f"  Average difference: {avg_diff:.1f} points - {overall_agreement}"
                ])
        
        report_lines.append("\n✅ Comprehensive analysis complete!")
        
        report = "\n".join(report_lines)
        
        # Save to file if requested
        if save_to_file:
            with open(save_to_file, 'w', encoding='utf-8') as f:
                f.write(report)
        
        return report
    
    def analyze_problem(self, problem_id: str, verbose: bool = True) -> Dict[str, Any]:
        """
        Perform complete analysis of a problem and return enhanced structured results.
        
        Args:
            problem_id: ID of the problem to analyze
            verbose: Whether to print progress information
            
        Returns:
            Dictionary containing all analysis results with enhanced data
        """
        if verbose:
            print(f"🔍 Analyzing problem: {problem_id}")
        
        problem_data = self.load_problem_data(problem_id)
        
        if not problem_data:
            return {'error': f'No data found for problem {problem_id}'}
        
        # Perform all analyses
        overview = self.get_problem_overview(problem_data)
        grading_results = self.extract_grading_results(problem_data)
        milestone_analysis = self.analyze_milestones(grading_results)
        error_analysis = self.extract_error_analysis(problem_data)
        comparison = self.compare_with_human(grading_results, overview['human_score'])
        summary_stats = self.generate_summary_statistics(grading_results, overview['human_score'])
        intermediate_stages = self.extract_intermediate_stages(problem_data)
        solution_analysis = self.analyze_solution_content(problem_data)
        
        if verbose:
            print(f"✅ Analysis complete. Found {summary_stats['total_methods']} grading methods across {len(intermediate_stages)} models.")
        
        return {
            'problem_id': problem_id,
            'overview': overview,
            'grading_results': grading_results,
            'milestone_analysis': milestone_analysis,
            'error_analysis': error_analysis,
            'human_comparison': comparison,
            'summary_statistics': summary_stats,
            'intermediate_stages': intermediate_stages,
            'solution_content_analysis': solution_analysis,
            'analysis_metadata': {
                'total_stages': sum(len(stages) for stages in intermediate_stages.values()),
                'analysis_timestamp': problem_data.get('created_at', 'Unknown'),
                'analyzer_version': '2.0_enhanced'
            }
        } 