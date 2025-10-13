"""
DSPY Signatures

Defines input/output signatures for different stages of the grading workflow.
"""

import dspy


class ClusteringSignature(dspy.Signature):
    """Cluster expert solutions by approach and select representatives."""
    prompt = dspy.InputField(desc="Formatted prompt with problem and expert solutions")
    clusters_json = dspy.OutputField(desc="JSON array of solution clusters with representatives")


class SimilaritySignature(dspy.Signature):
    """Assess similarity between student solution and expert representatives."""
    prompt = dspy.InputField(desc="Formatted prompt with problem, representatives, and student solution")
    match_json = dspy.OutputField(desc="JSON object with closest representative match")


class AnalysisSignature(dspy.Signature):
    """Analyze solution approach and strategic insights."""
    prompt = dspy.InputField(desc="Formatted prompt with problem and model solution")
    analysis = dspy.OutputField(desc="Strategic analysis of the solution approach")


class RubricSignature(dspy.Signature):
    """Design grading rubric based on problem and solution analysis."""
    prompt = dspy.InputField(desc="Formatted prompt with problem, solution, and analysis")
    rubric = dspy.OutputField(desc="Detailed grading rubric out of 7 points")


class GradingSignature(dspy.Signature):
    """Grade student solution using provided rubric."""
    prompt = dspy.InputField(desc="Formatted prompt with problem, solution, rubric, and student work")
    grade_json = dspy.OutputField(desc="JSON grading result with score and justification")


class AbsoluteGradingSignature(dspy.Signature):
    """Grade student solution without reference to expert solutions."""
    prompt = dspy.InputField(desc="Formatted prompt with problem and student solution")
    grade_json = dspy.OutputField(desc="JSON grading result with score and justification")


class ThreeStageGradingSignature(dspy.Signature):
    """Grade student solution using similar expert solution as reference."""
    prompt = dspy.InputField(desc="Formatted prompt with problem, student solution, and reference")
    grade_json = dspy.OutputField(desc="JSON grading result with score and justification") 