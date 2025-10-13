"""
Meta-Grader Example Script

This script demonstrates how to use the meta-grader to synthesize
results from multiple grading methods.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.core.grader import MathOlympiadGrader
from src.core.meta_grader_integration import integrate_meta_grader_workflow
from src.storage.cache_manager import PysonDBManager
from src.data_structures.enums import SolutionAnalysisType, RubricDesignType
from src.analysis.single_problem_analyzer import SingleProblemAnalyzer


def run_meta_grader_demo():
    """
    Demonstrate the meta-grader workflow with a sample problem.
    """
    print("Meta-Grader Demonstration")
    print("=" * 60)
    
    # Integrate meta-grader into the MathOlympiadGrader class
    integrate_meta_grader_workflow(MathOlympiadGrader)
    
    # Initialize services
    pysondb_manager = PysonDBManager("intermediate_results.json")
    
    # Initialize grader
    grader = MathOlympiadGrader(
        model="gemini-2.5-flash",
        cache_stages=True,
        pysondb_manager=pysondb_manager,
        remove_tags=True,
        api_config={
            "temperature": 0.5,
            "max_output_tokens": 8192
        }
    )
    
    # Example problem
    problem = """
    In triangle ABC, let I be the incenter. The incircle touches sides BC, CA, and AB at points D, E, and F respectively. 
    Prove that the lines AD, BE, and CF are concurrent (meet at a single point).
    """
    
    student_solution = """
    Let's use mass point geometry to prove this.
    
    First, I'll assign masses to the vertices. Since the incircle touches the sides, we know:
    - BD = BF (tangent segments from B)
    - CD = CE (tangent segments from C)  
    - AE = AF (tangent segments from A)
    
    Let's denote:
    - BC = a, CA = b, AB = c
    - s = (a + b + c)/2 (semiperimeter)
    
    Then:
    - AE = AF = s - a
    - BD = BF = s - b
    - CD = CE = s - c
    
    Now I'll assign masses:
    - Mass at A = (s - a)
    - Mass at B = (s - b)
    - Mass at C = (s - c)
    
    With these masses, the center of mass of:
    - Points B and C is at D (since BD·(s-c) = CD·(s-b))
    - Points A and C is at E (since AE·(s-c) = CE·(s-a))
    - Points A and B is at F (since AF·(s-b) = BF·(s-a))
    
    By the properties of mass points, the lines AD, BE, and CF all pass through the center of mass 
    of the system (A, B, C) with the assigned masses.
    
    Therefore, AD, BE, and CF are concurrent. This point is known as the Gergonne point.
    """
    
    expert_solutions = [
        """
        We'll use Ceva's theorem to prove the concurrency.
        
        By Ceva's theorem, lines AD, BE, CF are concurrent if and only if:
        (BD/DC) · (CE/EA) · (AF/FB) = 1
        
        Since the incircle touches the sides:
        - BD = BF = s - b (tangent segments from B)
        - CD = CE = s - c (tangent segments from C)
        - AE = AF = s - a (tangent segments from A)
        
        Therefore:
        BD/DC = (s-b)/(s-c)
        CE/EA = (s-c)/(s-a)
        AF/FB = (s-a)/(s-b)
        
        Computing the product:
        (BD/DC) · (CE/EA) · (AF/FB) = [(s-b)/(s-c)] · [(s-c)/(s-a)] · [(s-a)/(s-b)] = 1
        
        By Ceva's theorem, AD, BE, CF are concurrent.
        """,
        """
        We can use barycentric coordinates. The point where the incircle touches BC has 
        barycentric coordinates [0 : s-c : s-b] where s is the semiperimeter.
        
        Similarly, E has coordinates [s-a : 0 : s-c] and F has coordinates [s-a : s-b : 0].
        
        The line AD passes through all points of the form λA + μD for λ + μ = 1.
        In barycentric coordinates, these are points [λ : μ(s-c) : μ(s-b)].
        
        By similar analysis for BE and CF, we can show they all pass through the point
        with barycentric coordinates [s-a : s-b : s-c], which is the Gergonne point.
        """
    ]
    
    # Set problem ID for caching
    grader.current_problem_id = "demo_gergonne_point"
    
    print("\n1. Running individual grading workflows...")
    print("-" * 40)
    
    # Run different grading workflows
    results = []
    
    # Configuration 1: Plain analysis with milestone-based rubric
    print("\nWorkflow 1: Plain + Milestone-Based")
    result1 = grader.run_6stage_workflow(
        problem=problem,
        student_solution=student_solution,
        expert_solutions=expert_solutions,
        solution_analysis_type=SolutionAnalysisType.PLAIN,
        rubric_design_type=RubricDesignType.MILESTONE_BASED
    )
    results.append(result1)
    print(f"Score: {result1['grade'].get('final_score', {}).get('points', 'N/A')}/7")
    
    # Configuration 2: Plain analysis with plain rubric
    print("\nWorkflow 2: Plain + Plain")
    result2 = grader.run_6stage_workflow(
        problem=problem,
        student_solution=student_solution,
        expert_solutions=expert_solutions,
        solution_analysis_type=SolutionAnalysisType.PLAIN,
        rubric_design_type=RubricDesignType.PLAIN
    )
    results.append(result2)
    print(f"Score: {result2['grade'].get('final_score', {}).get('points', 'N/A')}/7")
    
    # Configuration 3: Approachability analysis with hybrid rubric
    print("\nWorkflow 3: Approachability + Hybrid")
    result3 = grader.run_6stage_workflow(
        problem=problem,
        student_solution=student_solution,
        expert_solutions=expert_solutions,
        solution_analysis_type=SolutionAnalysisType.APPROACHABILITY,
        rubric_design_type=RubricDesignType.MILESTONE_APPROACHABILITY_HYBRID
    )
    results.append(result3)
    print(f"Score: {result3['grade'].get('final_score', {}).get('points', 'N/A')}/7")
    
    print("\n2. Running meta-grader to synthesize results...")
    print("-" * 40)
    
    # Run meta-grader
    meta_result = grader.run_meta_grader_workflow(
        problem=problem,
        student_solution=student_solution,
        expert_solutions=expert_solutions,
        previous_results=results
    )
    
    # Display meta-grader results
    print("\nMeta-Grader Analysis:")
    print("=" * 60)
    
    final_assessment = meta_result.get('final_assessment', {})
    print(f"\nFinal Score: {final_assessment.get('score', 'N/A')}/7")
    print(f"Grade: {final_assessment.get('grade', 'N/A')}")
    print(f"Confidence: {final_assessment.get('confidence_level', 'N/A')}")
    
    print(f"\nPrimary Justification:")
    print(final_assessment.get('primary_justification', 'N/A'))
    
    feedback = meta_result.get('integrated_feedback', {})
    print(f"\nSummary:")
    print(feedback.get('summary', 'N/A'))
    
    print(f"\nStrengths:")
    for strength in feedback.get('strengths', []):
        print(f"  • {strength}")
    
    print(f"\nAreas for Improvement:")
    for area in feedback.get('areas_for_improvement', []):
        print(f"  • {area}")
    
    # Analyze score reconciliation
    meta_analysis = meta_result.get('meta_analysis', {})
    score_reconciliation = meta_analysis.get('score_reconciliation', {})
    
    print(f"\n3. Score Reconciliation Analysis")
    print("-" * 40)
    print(f"Consensus Level: {score_reconciliation.get('consensus_level', 'N/A')}")
    print(f"Score Variance Explanation: {score_reconciliation.get('score_variance_explanation', 'N/A')}")
    
    # Save detailed report
    print(f"\n4. Generating comprehensive report...")
    print("-" * 40)
    
    analyzer = SingleProblemAnalyzer("intermediate_results.json")
    report = analyzer.generate_report("demo_gergonne_point", save_to_file="meta_grader_demo_report.txt")
    print("Report saved to: meta_grader_demo_report.txt")
    
    print("\nMeta-Grader demonstration completed!")


if __name__ == "__main__":
    run_meta_grader_demo() 