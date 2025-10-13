"""
Meta-Grader Module

This module implements the meta-grader agent that reviews all graders' work
and provides a final comprehensive assessment.
"""

import json
from typing import Dict, List, Any, Optional
from pathlib import Path

from .modules import ConfigurableModule, ModuleSpec
from ..data_structures.problem import ProblemData
from ..data_structures.grading import GradingResult

from ..analysis.single_problem_analyzer import SingleProblemAnalyzer
from ..utils.prompt_utils import load_prompt


def MetaGraderModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """
    Meta-Grader module that synthesizes all grading results and provides
    a final authoritative assessment.
    """
    # Define the error response structure for meta-grader
    error_response = {
        "meta_analysis": {
            "score_reconciliation": {
                "method_scores": {},
                "score_variance_explanation": "No response received from the model",
                "consensus_level": "Unknown",
                "reconciliation_reasoning": "Unable to analyze due to system error"
            },
            "milestone_validation": {
                "agreed_achievements": [],
                "disputed_achievements": [],
                "overlooked_elements": []
            },
            "error_validation": {
                "confirmed_errors": [],
                "disputed_errors": [],
                "additional_issues": ["System error: No response from model"]
            }
        },
        "critical_review": {
            "mathematical_correctness": {
                "overall_assessment": "Unable to assess due to system error",
                "verified_claims": [],
                "problematic_claims": [],
                "logical_flow_quality": "Unknown"
            },
            "solution_quality": {
                "organization": "Not evaluated",
                "clarity": "Not evaluated", 
                "rigor": "Not evaluated",
                "completeness": "Not evaluated"
            },
            "strategic_assessment": {
                "approach_evaluation": "Not evaluated",
                "efficiency": "Not evaluated",
                "creativity_insights": "Not evaluated",
                "missed_opportunities": []
            }
        },
        "final_assessment": {
            "score": 0,
            "confidence_level": "Low",
            "grade": "F",
            "primary_justification": "Unable to provide assessment due to system error",
            "score_breakdown": {
                "earned_points": [],
                "lost_points": []
            }
        },
        "integrated_feedback": {
            "summary": "System error prevented analysis",
            "strengths": [],
            "areas_for_improvement": ["Unable to evaluate due to system error"],
            "specific_corrections": [],
            "learning_recommendations": []
        },
        "meta_grader_notes": {
            "methodology": "Error response due to system failure",
            "key_decision_points": [],
            "limitations": ["System error prevented analysis"],
            "confidence_factors": []
        }
    }
    
    # Create module specification
    spec = ModuleSpec(
        name="MetaGraderModule",
        schema_key="meta_grader",
        output_field="meta_analysis_json",
        error_response=error_response,
        uses_structured_output=True
    )
    
    return ConfigurableModule(spec, model_name, api_config, full_config)


class MetaGraderWrapper:
    """
    Wrapper class that provides the enhanced meta-grader functionality
    around the basic ConfigurableModule.
    """
    
    def __init__(self, model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
        """
        Initialize the meta-grader wrapper.
        
        Args:
            model_name: Name of the LLM model
            api_config: API configuration
            full_config: Full configuration including schemas
        """
        self.module = MetaGraderModule(model_name, api_config, full_config)
        self.analyzer = SingleProblemAnalyzer()
        self.prompt_template = None
        self._load_prompt()
    
    def _load_prompt(self):
        """Load the meta-grader prompt template."""
        try:
            self.prompt_template = load_prompt("prompts/graders/meta_grader.MD")
        except:
            # Fallback to direct file reading
            prompt_path = Path("prompts/graders/meta_grader.MD")
            if prompt_path.exists():
                with open(prompt_path, 'r', encoding='utf-8') as f:
                    self.prompt_template = f.read()
    
    def prepare_comprehensive_input(
        self,
        problem_data: ProblemData,
        grading_results: List[GradingResult],
        intermediate_results: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Prepare comprehensive input for the meta-grader including all analysis data.
        
        Args:
            problem_data: Problem data
            grading_results: List of grading results from different methods
            intermediate_results: Optional intermediate stage results
            
        Returns:
            Formatted input string for the meta-grader
        """
        # Load problem data if we have the ID
        if hasattr(problem_data, 'problem_id') and problem_data.problem_id:
            full_problem_data = self.analyzer.load_problem_data(problem_data.problem_id)
            if full_problem_data:
                # Extract all analysis components
                overview = self.analyzer.get_problem_overview(full_problem_data)
                grading_analysis = self.analyzer.extract_grading_results(full_problem_data)
                milestone_analysis = self.analyzer.analyze_milestones(grading_analysis)
                error_analysis = self.analyzer.extract_error_analysis(full_problem_data)
                intermediate_stages = self.analyzer.extract_intermediate_stages(full_problem_data)
                solution_analysis = self.analyzer.analyze_solution_content(full_problem_data)
                summary_stats = self.analyzer.generate_summary_statistics(
                    grading_analysis, 
                    overview['human_score']
                )
            else:
                # Fallback to basic data
                grading_analysis = self._extract_basic_grading_data(grading_results)
                error_analysis = {}
                milestone_analysis = {}
                intermediate_stages = {}
                solution_analysis = {}
                summary_stats = {}
        else:
            grading_analysis = self._extract_basic_grading_data(grading_results)
            error_analysis = {}
            milestone_analysis = {}
            intermediate_stages = {}
            solution_analysis = {}
            summary_stats = {}
        
        # Format the comprehensive input
        sections = []
        
        # Problem Statement
        sections.append(f"[Problem Statement]:\n{problem_data.problem_statement}")
        
        # Student Solution
        sections.append(f"\n[Student Solution]:\n{problem_data.student_solution}")
        
        # Expert Solutions
        if problem_data.expert_solutions:
            expert_section = "\n[Expert Solutions]:"
            for i, solution in enumerate(problem_data.expert_solutions[:3], 1):  # Limit to 3
                expert_section += f"\n\nExpert Solution {i}:\n{solution}"
            sections.append(expert_section)
        
        # Grading Results
        grading_section = "\n[Grading Results]:"
        if grading_analysis:
            grading_section += "\n" + json.dumps(grading_analysis, indent=2)
        else:
            # Fallback format
            for result in grading_results:
                grading_section += f"\n\nMethod: {result.workflow_type}"
                grading_section += f"\nScore: {result.final_score}"
                grading_section += f"\nReasoning: {result.grading_output}"
        sections.append(grading_section)
        
        # Error Analysis
        if error_analysis:
            sections.append(f"\n[Error Analysis]:\n{json.dumps(error_analysis, indent=2)}")
        
        # Intermediate Stage Results
        if intermediate_stages:
            sections.append(f"\n[Intermediate Stage Results]:\n{json.dumps(intermediate_stages, indent=2)}")
        
        # Method Comparison Data
        if summary_stats:
            comparison_data = {
                'score_statistics': summary_stats,
                'milestone_analysis_summary': milestone_analysis,
                'solution_content_analysis': solution_analysis
            }
            sections.append(f"\n[Method Comparison Data]:\n{json.dumps(comparison_data, indent=2)}")
        
        return "\n".join(sections)
    
    def _extract_basic_grading_data(self, grading_results: List[GradingResult]) -> Dict:
        """Extract basic grading data when full analysis is not available."""
        basic_data = {}
        
        for result in grading_results:
            method_name = str(result.workflow)
            # Extract score from grade
            score = 0
            if isinstance(result.grade, dict):
                overall = result.grade.get('overall_assessment', {})
                score = overall.get('score', 0)
                if 'final_score' in result.grade:
                    score = result.grade['final_score'].get('points', 0)
            
            basic_data[method_name] = {
                'score': score,
                'grade': result.grade,
                'config': result.config,
                'error': result.error
            }
        
        return basic_data
    
    def grade_with_meta_analysis(
        self,
        problem_data: ProblemData,
        grading_results: List[GradingResult],
        intermediate_results: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Perform meta-grading analysis on all grading results.
        
        Args:
            problem_data: Problem data
            grading_results: List of grading results from different methods
            intermediate_results: Optional intermediate stage results
            
        Returns:
            Meta-grader analysis result
        """
        # Prepare comprehensive input
        formatted_input = self.prepare_comprehensive_input(
            problem_data, 
            grading_results, 
            intermediate_results
        )
        
        # Build the full prompt
        if self.prompt_template:
            full_prompt = self.prompt_template + "\n\n" + formatted_input
        else:
            full_prompt = formatted_input
        
        # Call the module
        result = self.module(prompt=full_prompt)
        
        # Parse and validate response
        if isinstance(result, dict):
            # Already parsed
            return result
        else:
            # Try to parse if string
            try:
                meta_result = json.loads(result) if isinstance(result, str) else result
                self._validate_meta_result(meta_result)
                return meta_result
            except (json.JSONDecodeError, ValueError) as e:
                return {
                    "error": f"Failed to parse meta-grader response: {str(e)}",
                    "raw_response": result
                }
    
    def _validate_meta_result(self, result: Dict[str, Any]) -> None:
        """Validate the meta-grader result structure."""
        required_keys = ['meta_analysis', 'critical_review', 'final_assessment', 'integrated_feedback']
        
        for key in required_keys:
            if key not in result:
                raise ValueError(f"Missing required key: {key}")
        
        # Validate final score
        final_score = result.get('final_assessment', {}).get('score')
        if not isinstance(final_score, (int, float)) or not 0 <= final_score <= 7:
            raise ValueError(f"Invalid final score: {final_score}")
    
    def generate_meta_grading_result(
        self,
        problem_data: ProblemData,
        meta_result: Dict[str, Any],
        original_results: List[GradingResult]
    ) -> GradingResult:
        """
        Generate a GradingResult object from the meta-grader output.
        
        Args:
            problem_data: Problem data
            meta_result: Meta-grader analysis result
            original_results: Original grading results
            
        Returns:
            GradingResult object for the meta-grader
        """
        # Extract key information
        final_assessment = meta_result.get('final_assessment', {})
        
        # Create intermediate results that include all analysis
        intermediate_results = {
            'meta_analysis': meta_result.get('meta_analysis', {}),
            'critical_review': meta_result.get('critical_review', {}),
            'integrated_feedback': meta_result.get('integrated_feedback', {}),
            'original_scores': {
                str(r.workflow_type): r.final_score for r in original_results
            }
        }
        
        # Format grading output
        grading_output = self._format_meta_grading_output(meta_result)
        
        # Format grade as expected by GradingResult
        grade = {
            'overall_assessment': {
                'score': final_assessment.get('score', 0),
                'rationale': final_assessment.get('primary_justification', '')
            },
            'meta_analysis': meta_result.get('meta_analysis', {}),
            'critical_review': meta_result.get('critical_review', {}),
            'integrated_feedback': meta_result.get('integrated_feedback', {})
        }
        
        return GradingResult(
            problem_id=problem_data.problem_id if hasattr(problem_data, 'problem_id') else 'unknown',
            workflow="meta_grader",
            grade=grade,
            config={'meta_grader': True},
            error=meta_result.get('error')
        )
    
    def _format_meta_grading_output(self, meta_result: Dict[str, Any]) -> str:
        """Format the meta-grader output as a readable string."""
        final_assessment = meta_result.get('final_assessment', {})
        feedback = meta_result.get('integrated_feedback', {})
        
        output = f"""META-GRADER FINAL ASSESSMENT

Score: {final_assessment.get('score', 'N/A')}/7
Grade: {final_assessment.get('grade', 'N/A')}
Confidence: {final_assessment.get('confidence_level', 'N/A')}

PRIMARY JUSTIFICATION:
{final_assessment.get('primary_justification', 'N/A')}

SUMMARY:
{feedback.get('summary', 'N/A')}

STRENGTHS:
{chr(10).join('• ' + s for s in feedback.get('strengths', []))}

AREAS FOR IMPROVEMENT:
{chr(10).join('• ' + a for a in feedback.get('areas_for_improvement', []))}
"""
        
        return output 