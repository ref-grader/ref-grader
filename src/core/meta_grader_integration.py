"""
Meta-Grader Integration Module

This module integrates the meta-grader into the existing workflow system.
"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from ..data_structures.enums import WORKFLOW_TYPES
from ..llm_modules.meta_grader import MetaGraderWrapper
from ..utils.prompt_utils import load_prompt, append_data_to_prompt
from ..utils.tag_processing import process_solution_tags
from ..utils.caching import generate_unified_stage_key


@dataclass
class MetaGraderWorkflowResult:
    """Result from meta-grader workflow."""
    workflow: str
    meta_analysis: Dict[str, Any]
    final_assessment: Dict[str, Any]
    integrated_feedback: Dict[str, Any]
    original_results: List[Dict[str, Any]]


class MetaGraderWorkflow:
    """
    Meta-grader workflow that synthesizes results from multiple grading methods.
    """
    
    def __init__(self, grader: "MathOlympiadGrader"):
        """
        Initialize the meta-grader workflow.
        
        Args:
            grader: The main grader instance
        """
        self.grader = grader
        self.meta_grader_wrapper = MetaGraderWrapper(
            grader.model_name, 
            grader.model_service.api_config or {},
            grader.full_config
        )
    
    def run(
        self,
        problem: str,
        student_solution: str,
        expert_solutions: List[str],
        previous_results: List[Dict[str, Any]],
        problem_id: Optional[str] = None
    ) -> MetaGraderWorkflowResult:
        """
        Run the meta-grader workflow.
        
        Args:
            problem: Problem statement
            student_solution: Student's solution
            expert_solutions: List of expert solutions
            previous_results: Previous grading results to analyze
            problem_id: Optional problem ID for caching
            
        Returns:
            MetaGraderWorkflowResult with comprehensive analysis
        """
        # Check cache if enabled
        if self.grader.cache_stages and self.grader.pysondb_manager and problem_id:
            cache_key = generate_unified_stage_key("meta_grader")
            stage_inputs = {
                "problem": problem,
                "student_solution": student_solution,
                "previous_results_count": len(previous_results)
            }
            
            cached_result = self.grader.pysondb_manager.get_stage_result(
                problem_id,
                cache_key,
                stage_inputs,
                self.grader.config_name
            )
            
            if cached_result:
                print(f"Using cached result for meta_grader")
                return self._format_result(cached_result, previous_results)
        
        # Create problem data object for the wrapper
        from ..data_structures.problem import ProblemData
        problem_dict = {
            'problem_id': problem_id or "unknown",
            'problem_statement': problem,
            'expert_solutions': expert_solutions,
            'student_solutions': {'S1': student_solution},
            'problem_metadata': {},
            'student_metadata': {'S1': {}}
        }
        problem_data = ProblemData.from_dict(problem_dict)
        
        # Convert previous results to GradingResult objects if needed
        from ..data_structures.grading import GradingResult
        grading_results = []
        for result in previous_results:
            if isinstance(result, dict):
                # Extract grading info from workflow result
                grade = result.get('grade', {})
                if isinstance(grade, dict):
                    overall = grade.get('overall_assessment', {})
                    score = overall.get('score', 0)
                    if 'final_score' in grade:
                        score = grade['final_score'].get('points', 0)
                else:
                    score = 0
                
                grading_results.append(GradingResult(
                    problem_id=problem_id or "unknown",
                    workflow=result.get('workflow', 'unknown'),
                    grade=grade,
                    config=result.get('config', {}),
                    error=None
                ))
            else:
                grading_results.append(result)
        
        # Call meta-grader wrapper
        result = self.meta_grader_wrapper.grade_with_meta_analysis(
            problem_data=problem_data,
            grading_results=grading_results
        )
        
        # Cache result if enabled
        if self.grader.cache_stages and self.grader.pysondb_manager and problem_id:
            cache_key = generate_unified_stage_key("meta_grader")
            stage_inputs = {
                "problem": problem,
                "student_solution": student_solution,
                "previous_results_count": len(previous_results)
            }
            
            self.grader.pysondb_manager.save_stage_result(
                problem_id,
                cache_key,
                stage_inputs,
                result,
                self.grader.config_name
            )
        
        return self._format_result(result, previous_results)
    
    def _format_result(
        self,
        meta_result: Dict[str, Any],
        previous_results: List[Dict[str, Any]]
    ) -> MetaGraderWorkflowResult:
        """Format the meta-grader result."""
        return MetaGraderWorkflowResult(
            workflow="META_GRADER",
            meta_analysis=meta_result.get('meta_analysis', {}),
            final_assessment=meta_result.get('final_assessment', {}),
            integrated_feedback=meta_result.get('integrated_feedback', {}),
            original_results=previous_results
        )


def integrate_meta_grader_workflow(grader_class):
    """
    Monkey-patch the MathOlympiadGrader class to add meta-grader support.
    
    Args:
        grader_class: The MathOlympiadGrader class to patch
    """
    def run_meta_grader_workflow(
        self,
        problem: str,
        student_solution: str,
        expert_solutions: List[str],
        previous_results: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Run the meta-grader workflow to synthesize previous grading results.
        
        Args:
            problem: Problem statement
            student_solution: Student's solution
            expert_solutions: List of expert solutions
            previous_results: Previous grading results to analyze
            
        Returns:
            Meta-grader analysis result
        """
        if not previous_results:
            # Collect previous results by running other workflows
            print("No previous results provided. Running standard workflows first...")
            previous_results = []
            
            # Run 6-stage workflow with different configurations
            configs = [
                {'solution_analysis': 'PLAIN', 'rubric_design': 'MILESTONE_BASED'},
                {'solution_analysis': 'PLAIN', 'rubric_design': 'PLAIN'},
                {'solution_analysis': 'APPROACHABILITY', 'rubric_design': 'MILESTONE_APPROACHABILITY_HYBRID'}
            ]
            
            for config in configs:
                try:
                    from ..data_structures.enums import SolutionAnalysisType, RubricDesignType
                    
                    analysis_type = SolutionAnalysisType[config['solution_analysis']]
                    rubric_type = RubricDesignType[config['rubric_design']]
                    
                    result = self.run_6stage_workflow(
                        problem=problem,
                        student_solution=student_solution,
                        expert_solutions=expert_solutions,
                        solution_analysis_type=analysis_type,
                        rubric_design_type=rubric_type
                    )
                    previous_results.append(result)
                except Exception as e:
                    print(f"Error running workflow with config {config}: {e}")
        
        # Initialize and run meta-grader workflow
        meta_workflow = MetaGraderWorkflow(self)
        result = meta_workflow.run(
            problem=problem,
            student_solution=student_solution,
            expert_solutions=expert_solutions,
            previous_results=previous_results,
            problem_id=self.current_problem_id
        )
        
        # Format as standard workflow result
        return {
            "workflow": "META_GRADER",
            "meta_analysis": result.meta_analysis,
            "final_assessment": result.final_assessment,
            "integrated_feedback": result.integrated_feedback,
            "original_results": result.original_results,
            "grade": result.final_assessment  # For compatibility
        }
    
    # Add the method to the class
    grader_class.run_meta_grader_workflow = run_meta_grader_workflow
    
    # Update workflow types if not already present
    if "META_GRADER" not in WORKFLOW_TYPES:
        WORKFLOW_TYPES["META_GRADER"] = "meta_grader"
    
    print("Meta-grader workflow integrated successfully!")


# Usage:
# from src.core.grader import MathOlympiadGrader
# from src.core.meta_grader_integration import integrate_meta_grader_workflow
# 
# integrate_meta_grader_workflow(MathOlympiadGrader)
# 
# grader = MathOlympiadGrader(...)
# result = grader.run_meta_grader_workflow(problem, student_solution, expert_solutions) 