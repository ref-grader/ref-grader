"""
LLM Modules Package

Contains DSPY-specific modules, signatures, and custom prediction modules
for the agentic grader system.
"""

from .modules import (
    SolutionClusteringModule,
    SimilarityAssessmentModule, 
    SolutionAnalysisModule,
    RubricDesignModule,
    RelativeGradingModule,
    ExplicitErrorAnalysisGradingModule,
    AbsoluteGradingModule,
    ThreeStageGradingModule,
    ErrorAnalysisWithScoreModule,
    ErrorAnalysisInferredLabelModule,
    ErrorAnalysisWithLabelModule
)
from .predictors import create_custom_predict_module
from .signatures import (
    ClusteringSignature,
    SimilaritySignature,
    AnalysisSignature,
    RubricSignature,
    GradingSignature
)

__all__ = [
    "SolutionClusteringModule",
    "SimilarityAssessmentModule",
    "SolutionAnalysisModule", 
    "RubricDesignModule",
    "RelativeGradingModule",
    "ExplicitErrorAnalysisGradingModule",
    "AbsoluteGradingModule",
    "ThreeStageGradingModule",
    "ErrorAnalysisWithScoreModule",
    "ErrorAnalysisInferredLabelModule",
    "ErrorAnalysisWithLabelModule",
    "create_custom_predict_module",
    "ClusteringSignature",
    "SimilaritySignature",
    "AnalysisSignature",
    "RubricSignature",
    "GradingSignature"
] 