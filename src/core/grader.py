"""
Math Olympiad Grader

Core grader that orchestrates the different workflow stages
for evaluating mathematical solutions.
"""

# ======================================================================================
# IMPORTS & BASIC SETUP
# ======================================================================================
import random
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional
from hydra.utils import instantiate
from tenacity import Retrying

from ..data_structures.enums import (ErrorAnalysisType, GraderType,
                                     ReferenceSelectionType, RubricDesignType,
                                     SolutionAnalysisType, WORKFLOW_TYPES)
from ..llm_modules.modules import (AbsoluteGradingModule,
                                   ErrorAnalysisInferredLabelModule,
                                   ErrorAnalysisWithLabelModule,
                                   ErrorAnalysisWithScoreModule,
                                   ExplicitErrorAnalysisGradingModule,
                                   RelativeGradingModule, RubricDesignModule,
                                   SimilarityAssessmentModule,
                                   SolutionAnalysisModule,
                                   SolutionClusteringModule, StrictGradingModule,
                                   ThreeStageGradingModule,
                                   module_factory)


from ..storage.cache_manager import PysonDBManager
from ..utils.caching import generate_unified_stage_key
from ..utils.prompt_utils import (append_data_to_prompt,
                                  format_3stage_prompt,
                                  format_error_analysis_prompt,
                                  format_stage2_prompt, get_prompt_path,
                                  load_prompt, format_json_to_markdown)
from ..utils.tag_processing import process_solution_tags
from ..config_handler.llm_config import ModelConfigurationService


# ======================================================================================
# WORKFLOW ENGINE: DATACLASSES, REGISTRY, AND RUNNERS
# ======================================================================================
@dataclass
class _StageContext:
    """Helper dataclass to pass stage context to the generic executor."""
    stage_name: str
    prompt_path: str
    format_fn: Callable[[str], str]
    module: Any
    stage_inputs: Dict[str, Any]
    cache_key_kwargs: Dict[str, Any]

@dataclass
class StageSpec:
    """Specification of a single workflow stage."""
    name: str
    prompt_key: str
    formatter: Callable[[str, Dict[str, Any], "MathOlympiadGrader"], str]
    module_factory: Callable[["MathOlympiadGrader", Dict[str, Any]], Any]
    cache_kw_fn: Callable[[Dict[str, Any], "MathOlympiadGrader"], Dict[str, Any]] = lambda ctx, grader: {}
    stage_inputs_fn: Callable[[Dict[str, Any], "MathOlympiadGrader"], Dict[str, Any]] = lambda ctx, grader: {}

class _BaseWorkflow:
    """Template-method workflow runner built on StageSpec registry."""
    def __init__(self, grader: "MathOlympiadGrader", stages: List[str], context: Dict[str, Any]):
        self.g = grader
        self.stage_keys = stages
        self.ctx = context

    def run(self) -> Dict[str, Any]:
        for key in self.stage_keys:
            spec: StageSpec = STAGE_REGISTRY[key]
            
            # Allow dynamic prompt key based on context (for error analysis)
            prompt_key = spec.prompt_key
            if key == "error_analysis":
                analysis_type = self.ctx.get("analysis_type", ErrorAnalysisType.WITH_SCORE)
                prompt_key = f"error_analysis_{analysis_type.value}"

            # Build context for dynamic prompt path resolution
            prompt_context = {}
            if key == "analysis":
                # Map solution_analysis_type to analysis_type for prompt path resolution
                analysis_type = self.ctx.get("solution_analysis_type", SolutionAnalysisType.PLAIN)
                prompt_context["analysis_type"] = analysis_type.value
            elif key == "rubric":
                # Map rubric_design_type to rubric_type for prompt path resolution
                rubric_type = self.ctx.get("rubric_design_type", RubricDesignType.PLAIN)
                prompt_context["rubric_type"] = rubric_type.value
            
            prompt_path = get_prompt_path(prompt_key, prompt_context)
            base_prompt = load_prompt(prompt_path)
            full_prompt = spec.formatter(base_prompt, self.ctx, self.g)
            module_instance = spec.module_factory(self.g, self.ctx)
            
            stage_ctx = _StageContext(
                stage_name=spec.name,
                prompt_path=prompt_path,
                format_fn=lambda _: full_prompt,
                module=module_instance,
                stage_inputs=spec.stage_inputs_fn(self.ctx, self.g),
                cache_key_kwargs=spec.cache_kw_fn(self.ctx, self.g),
            )
            result = self.g._execute_stage(stage_ctx, self.ctx)
            self._merge_result(key, result)
        return self.ctx

    def _merge_result(self, key: str, value: Any):
        self.ctx[key] = value

class _Main5StageWorkflow(_BaseWorkflow):
    def __init__(self, grader: "MathOlympiadGrader", context: Dict[str, Any]):
        super().__init__(grader, ["clustering", "similarity", "analysis", "rubric", "grading"], context)

    def _merge_result(self, key: str, value: Any):
        self.ctx[key] = value
        if key == "similarity":
            rep_id = value["closest_rep_id"]
            rep = next(c for c in self.ctx["clustering"] if c["class_id"] == rep_id)
            self.ctx["model_solution"] = rep["representative_solution"]

class _ThreeStageWorkflow(_BaseWorkflow):
    def __init__(self, grader: "MathOlympiadGrader", context: Dict[str, Any]):
        super().__init__(grader, ["clustering", "similarity", "3stage_grading"], context)
    
    def _merge_result(self, key: str, value: Any):
        self.ctx[key] = value
        if key == "similarity":
            selection_strat = self.ctx.get("reference_selection", ReferenceSelectionType.MOST_SIMILAR)
            if selection_strat == ReferenceSelectionType.MOST_SIMILAR:
                rep_id = value["closest_rep_id"]
                rep = next(c for c in self.ctx["clustering"] if c["class_id"] == rep_id)
                self.ctx["similar_solution"] = rep["representative_solution"]
                self.ctx["selected_cluster_id"] = rep_id
            elif selection_strat == ReferenceSelectionType.RANDOM:
                most_similar_id = value["closest_rep_id"]
                available = [c for c in self.ctx["clustering"] if c["class_id"] != most_similar_id]
                chosen = random.choice(available) if available else self.ctx["clustering"][0]
                self.ctx["similar_solution"] = chosen["representative_solution"]
                self.ctx["selected_cluster_id"] = chosen["class_id"]

class _AbsoluteGraderWorkflow(_BaseWorkflow):
    def __init__(self, grader: "MathOlympiadGrader", context: Dict[str, Any]):
        super().__init__(grader, ["absolute_grading"], context)

class _ErrorAnalysisWorkflow(_BaseWorkflow):
    def __init__(self, grader: "MathOlympiadGrader", context: Dict[str, Any]):
        super().__init__(grader, ["error_analysis"], context)

class _SixStageWorkflow(_BaseWorkflow):
    def __init__(self, grader: "MathOlympiadGrader", context: Dict[str, Any]):
        super().__init__(grader, [
            "clustering",
            "similarity",
            "analysis",
            "rubric",
            "error_propagation_analysis",
            "grading_with_error_analysis"
        ], context)

    def _merge_result(self, key: str, value: Any):
        self.ctx[key] = value
        if key == "similarity":
            rep_id = value["closest_rep_id"]
            rep = next(c for c in self.ctx["clustering"] if c["class_id"] == rep_id)
            self.ctx["model_solution"] = rep["representative_solution"]

def _select_grading_module(g: "MathOlympiadGrader", ctx: Dict[str, Any]):
    gt = ctx.get("grader_type", GraderType.FLEXIBLE)
    prompt_map = {
        GraderType.STRICT: "strict_grading",
        GraderType.EXPLICIT_ERROR_ANALYSIS: "explicit_error_analysis_grading",
        GraderType.FLEXIBLE_ORGANIZED: "relative_grading_organized",
        GraderType.FLEXIBLE: "relative_grading",
    }
    module_map = {
        GraderType.STRICT: g.strict_grading_module,
        GraderType.EXPLICIT_ERROR_ANALYSIS: g.explicit_error_analysis_grading_module,
        GraderType.FLEXIBLE_ORGANIZED: g.relative_grading_module,
        GraderType.FLEXIBLE: g.relative_grading_module,
    }
    STAGE_REGISTRY["grading"].prompt_key = prompt_map.get(gt, "relative_grading")
    return module_map.get(gt, g.relative_grading_module)

def _select_error_analysis_module(g: "MathOlympiadGrader", ctx: Dict[str, Any]):
    at = ctx.get("analysis_type", ErrorAnalysisType.WITH_SCORE)
    return {
        ErrorAnalysisType.WITH_SCORE: g.error_analysis_with_score_module,
        ErrorAnalysisType.INFERRED_LABEL: g.error_analysis_inferred_label_module,
        ErrorAnalysisType.WITH_LABEL: g.error_analysis_with_label_module,
    }.get(at, g.error_analysis_with_score_module)

STAGE_REGISTRY: Dict[str, StageSpec] = {
    "clustering": StageSpec(
        name="stage1", prompt_key="clustering",
        formatter=lambda bp, ctx, g: append_data_to_prompt(bp, problem=ctx["problem"], expert_solutions=ctx["expert_solutions"]),
        module_factory=lambda g, _: g.clustering_module,
        stage_inputs_fn=lambda ctx, grader: {
            "problem": ctx["problem"],
            "expert_solutions": ctx["expert_solutions"]
        },
    ),
    "similarity": StageSpec(
        name="stage2", prompt_key="similarity",
        formatter=lambda bp, ctx, g: format_stage2_prompt(bp, ctx["problem"], ctx["clustering"], process_solution_tags(ctx["student_solution"], remove_tags=True, validate_tags=g.enable_tag_validation)),
        module_factory=lambda g, _: g.similarity_module,
        stage_inputs_fn=lambda ctx, grader: {
            "problem": ctx["problem"],
            "representatives": ctx["clustering"],
            "student_solution": ctx["student_solution"],
            "remove_tags": True  # Always True for similarity assessment
        },
    ),
    "analysis": StageSpec(
        name="stage3", prompt_key="analysis",
        formatter=lambda bp, ctx, g: append_data_to_prompt(bp, problem=ctx["problem"], model_solution=ctx["model_solution"]),
        module_factory=lambda g, _: g.analysis_module,
        cache_kw_fn=lambda ctx, grader: {"solution_analysis_type": ctx.get("solution_analysis_type", SolutionAnalysisType.PLAIN)},
        stage_inputs_fn=lambda ctx, grader: {
            "problem": ctx["problem"],
            "model_solution": ctx["model_solution"],
            "analysis_type": ctx.get("solution_analysis_type", SolutionAnalysisType.PLAIN).value
        },
    ),
    "rubric": StageSpec(
        name="stage4", prompt_key="rubric",
        formatter=lambda bp, ctx, g: (append_data_to_prompt(bp, problem=ctx["problem"], model_solution=ctx["model_solution"]) + f"\n[Strategic Insights & Analysis]:\n{ctx['analysis']}\n"),
        module_factory=lambda g, _: g.rubric_module,
        cache_kw_fn=lambda ctx, grader: {"solution_analysis_type": ctx.get("solution_analysis_type", SolutionAnalysisType.PLAIN), "rubric_design_type": ctx.get("rubric_design_type", RubricDesignType.PLAIN)},
        stage_inputs_fn=lambda ctx, grader: {
            "problem": ctx["problem"],
            "model_solution": ctx["model_solution"],
            "strategic_analysis": ctx["analysis"],
            "design_type": ctx.get("rubric_design_type", RubricDesignType.PLAIN).value,
            "solution_analysis_type": ctx.get("solution_analysis_type", SolutionAnalysisType.PLAIN).value
        },
    ),
    "grading": StageSpec(
        name="stage5", prompt_key="relative_grading",
        formatter=lambda bp, ctx, g: append_data_to_prompt(bp, problem=ctx["problem"], model_solution=ctx["model_solution"], rubric=ctx["rubric"], student_solution=process_solution_tags(ctx["student_solution"], g.remove_tags, validate_tags=g.enable_tag_validation)),
        module_factory=_select_grading_module,
        cache_kw_fn=lambda ctx, grader: {"rubric_design_type": ctx.get("rubric_design_type", RubricDesignType.PLAIN), "remove_tags": grader.remove_tags, "grader_type": ctx.get("grader_type", GraderType.FLEXIBLE)},
        stage_inputs_fn=lambda ctx, grader: {
            "problem": ctx["problem"],
            "model_solution": ctx["model_solution"],
            "rubric": ctx["rubric"],
            "student_solution": ctx["student_solution"],
            "remove_tags": grader.remove_tags,
            "rubric_design_type": ctx.get("rubric_design_type", RubricDesignType.PLAIN).value,
            "grader_type": ctx.get("grader_type", GraderType.FLEXIBLE).value
        },
    ),
    "3stage_grading": StageSpec(
        name="stage3_grade", prompt_key="3stage_grading",
        formatter=lambda bp, ctx, g: format_3stage_prompt(bp, ctx["problem"], process_solution_tags(ctx["student_solution"], g.remove_tags, validate_tags=g.enable_tag_validation), ctx["similar_solution"]),
        module_factory=lambda g, _: g.three_stage_grading_module,
        cache_kw_fn=lambda ctx, grader: {
            "remove_tags": grader.remove_tags, 
            "reference_selection": ctx.get("reference_selection", ReferenceSelectionType.MOST_SIMILAR)
        },
        stage_inputs_fn=lambda ctx, grader: {
            "problem": ctx["problem"],
            "student_solution": ctx["student_solution"],
            "similar_solution": ctx["similar_solution"],
            "workflow": "3_stage_grade",
            "remove_tags": grader.remove_tags,
            "reference_selection": ctx.get("reference_selection", ReferenceSelectionType.MOST_SIMILAR).value
        },
    ),
    "absolute_grading": StageSpec(
        name="absolute_grade", prompt_key="absolute_grading",
        formatter=lambda bp, ctx, g: append_data_to_prompt(bp, problem=ctx["problem"], student_solution=process_solution_tags(ctx["student_solution"], g.remove_tags, validate_tags=g.enable_tag_validation)),
        module_factory=lambda g, _: g.absolute_grading_module,
        cache_kw_fn=lambda ctx, grader: {"remove_tags": grader.remove_tags},
        stage_inputs_fn=lambda ctx, grader: {
            "problem": ctx["problem"],
            "student_solution": ctx["student_solution"],
            "workflow": "absolute_grade",
            "remove_tags": grader.remove_tags
        },
    ),
    "error_propagation_analysis": StageSpec(
        name="stage5_error_analysis",
        prompt_key="error_propagation_analysis",
        formatter=lambda bp, ctx, g: append_data_to_prompt(
            bp,
            problem=ctx["problem"],
            model_solution=ctx["model_solution"],
            student_solution=process_solution_tags(ctx["student_solution"], g.remove_tags, validate_tags=g.enable_tag_validation)
        ),
        module_factory=lambda g, _: g.error_propagation_analysis_module or g.analysis_module,
        cache_kw_fn=lambda ctx, grader: {"remove_tags": grader.remove_tags},
        stage_inputs_fn=lambda ctx, grader: {
            "problem": ctx["problem"],
            "model_solution": ctx["model_solution"],
            "student_solution": ctx["student_solution"],
            "remove_tags": grader.remove_tags
        },
    ),
    "grading_with_error_analysis": StageSpec(
        name="stage6_grading_with_analysis",
        prompt_key="grading_with_error_analysis",
        formatter=lambda bp, ctx, g: append_data_to_prompt(
            bp,
            problem=ctx["problem"],
            model_solution=ctx["model_solution"],
            rubric=ctx["rubric"],
            student_solution=process_solution_tags(ctx["student_solution"], g.remove_tags, validate_tags=g.enable_tag_validation),
            error_analysis_results=format_json_to_markdown(ctx["error_propagation_analysis"])
        ),
        module_factory=lambda g, _: g.grading_with_error_analysis_module or g.relative_grading_module,
        cache_kw_fn=lambda ctx, grader: {"remove_tags": grader.remove_tags, "solution_analysis_type": ctx.get("solution_analysis_type", SolutionAnalysisType.PLAIN), "rubric_design_type": ctx.get("rubric_design_type", RubricDesignType.PLAIN)},
        stage_inputs_fn=lambda ctx, grader: {
            "problem": ctx["problem"],
            "model_solution": ctx["model_solution"],
            "rubric": ctx["rubric"],
            "student_solution": ctx["student_solution"],
            "error_analysis_results": ctx["error_propagation_analysis"],
            "remove_tags": grader.remove_tags
        },
    ),
    "error_analysis": StageSpec(
        name="error_analysis", prompt_key="error_analysis",
        formatter=lambda bp, ctx, g: format_error_analysis_prompt(bp, ctx["problem"], ctx["tagged_solution"], ctx.get("final_comments", ""), ctx.get("correctness_label")),
        module_factory=_select_error_analysis_module,
        cache_kw_fn=lambda ctx, grader: {"analysis_type": ctx.get("analysis_type", ErrorAnalysisType.WITH_SCORE)},
        stage_inputs_fn=lambda ctx, grader: {
            "problem": ctx["problem"],
            "tagged_solution": ctx["tagged_solution"],
            "final_comments": ctx.get("final_comments", ""),
            "correctness_label": ctx.get("correctness_label"),
            "analysis_type": ctx.get("analysis_type", ErrorAnalysisType.WITH_SCORE).value,
            "workflow": "error_analysis"
        },
    ),
}

# ======================================================================================
# MAIN GRADER CLASS
# ======================================================================================
class MathOlympiadGrader:
    """Core grader for Math Olympiad problems, orchestrating different workflows."""
    def __init__(
        self,
        model: str = "gpt-4",
        cache_stages: bool = True,
        pysondb_manager: Optional[PysonDBManager] = None,
        remove_tags: bool = False,
        api_config: Optional[Dict[str, Any]] = None,
        config_name: Optional[str] = None,
        full_config: Optional[Dict[str, Any]] = None,
        enable_tag_validation: bool = True
    ):
        self.model_name = model
        self.cache_stages = cache_stages
        self.pysondb_manager = pysondb_manager
        self.remove_tags = remove_tags
        self.enable_tag_validation = enable_tag_validation
        self.config_name = config_name
        self.full_config = full_config or {}
        self.current_problem_id = None
        
        # Initialize retry mechanism
        self.retrying: Retrying | None = None
        if "retry" in self.full_config:
            self.retrying = instantiate(self.full_config.retry)

        # Extract sampling config from full_config
        self.sampling_config = self.full_config.get('sampling', {})
        
        self.model_service = ModelConfigurationService()
        self.model_service.configure_model(model, api_config or {})
        self._initialize_modules()

    def _initialize_modules(self) -> None:
        """Initialize all DSPY modules with current model configuration."""
        api_config = self.model_service.api_config or {}
        # Pass full config to modules so they can access schemas
        self.clustering_module = SolutionClusteringModule(self.model_name, api_config, self.full_config)
        self.similarity_module = SimilarityAssessmentModule(self.model_name, api_config, self.full_config)
        self.analysis_module = SolutionAnalysisModule(self.model_name, api_config)
        self.rubric_module = RubricDesignModule(self.model_name, api_config)
        self.relative_grading_module = RelativeGradingModule(self.model_name, api_config, self.full_config)
        self.strict_grading_module = StrictGradingModule(self.model_name, api_config, self.full_config)
        self.explicit_error_analysis_grading_module = ExplicitErrorAnalysisGradingModule(self.model_name, api_config, self.full_config)
        self.absolute_grading_module = AbsoluteGradingModule(self.model_name, api_config)
        self.three_stage_grading_module = ThreeStageGradingModule(self.model_name, api_config, self.full_config)
        self.error_analysis_with_score_module = ErrorAnalysisWithScoreModule(self.model_name, api_config, self.full_config)
        self.error_analysis_inferred_label_module = ErrorAnalysisInferredLabelModule(self.model_name, api_config, self.full_config)
        self.error_analysis_with_label_module = ErrorAnalysisWithLabelModule(self.model_name, api_config, self.full_config)
        
        # The smart module factory will create the new modules dynamically from their schemas
        try:
            self.error_propagation_analysis_module = module_factory.create_module(
                'error_propagation_analysis', self.model_name, api_config, self.full_config
            )
        except Exception as e:
            print(f"Warning: Failed to create error_propagation_analysis_module: {e}")
            self.error_propagation_analysis_module = None
        
        try:
            self.grading_with_error_analysis_module = module_factory.create_module(
                'grading_with_error_analysis', self.model_name, api_config, self.full_config
            )
        except Exception as e:
            print(f"Warning: Failed to create grading_with_error_analysis_module: {e}")
            self.grading_with_error_analysis_module = None

    def _is_final_grader_stage(self, stage_name: str, stage_key: str) -> bool:
        """
        Check if this is a final grader stage that should be sampled.
        This uses a dual-check for robustness:
        1. Checks if the stage's role (`stage_name`) is a known final grader.
        2. Checks that the cache key (`stage_key`) does not indicate an analysis stage.
        """
        # This checks the `StageSpec.name` attribute, not the registry key.
        final_stage_names = {
            'stage5',                           # from 'grading'
            'stage3_grade',                     # from '3stage_grading'
            'absolute_grade',                   # from 'absolute_grading'
            'stage6_grading_with_analysis'      # from 'grading_with_error_analysis'
        }
        
        is_potential_final_stage = stage_name in final_stage_names
        is_not_analysis_stage = "_error_analysis" not in stage_key

        return is_potential_final_stage and is_not_analysis_stage

    def _should_sample(self) -> bool:
        """Check if sampling is enabled and configured."""
        return (self.sampling_config.get('enabled', False) and 
                self.sampling_config.get('num_samples', 1) > 1)

    def _run_sampling(self, ctx: _StageContext, base_result: Any, entity_id: Optional[str] = None) -> None:
        """Run additional samples for a final grader stage, only generating missing samples."""

        if not self._should_sample() or not self._should_save_cache():
            return
        print("Sampling is enabled")
        num_samples = self.sampling_config.get('num_samples', 1)
        sampling_temperature = self.sampling_config.get('temperature')

        print(f"Number of samples: {num_samples}")
        print(f"Sampling temperature: {sampling_temperature}")
        
        # Get the stage key for operations
        stage_key = generate_unified_stage_key(ctx.stage_name, **ctx.cache_key_kwargs)
        
        # Check existing stage result and sampling_results
        existing_stage_data = self.pysondb_manager.get_stage_result(
            self.current_problem_id, stage_key, ctx.stage_inputs, self.config_name, entity_id
        ) if self.pysondb_manager else None
        
        existing_samples = []
        if existing_stage_data and isinstance(existing_stage_data, dict):
            # Check if this is the actual result or stage metadata
            if "sampling_results" in existing_stage_data:
                existing_samples = existing_stage_data["sampling_results"]
            else:
                # If we get the direct result, look up the full stage data structure
                problem_doc = self.pysondb_manager._get_from_memory_by_problem_id(self.current_problem_id)
                if problem_doc and "stage_cache" in problem_doc:
                    stage_cache = problem_doc["stage_cache"]
                    if (self.config_name in stage_cache and 
                        stage_key in stage_cache[self.config_name]):
                        
                        if entity_id is None:
                            stage_entry = stage_cache[self.config_name][stage_key]
                        else:
                            if entity_id in stage_cache[self.config_name][stage_key]:
                                stage_entry = stage_cache[self.config_name][stage_key][entity_id]
                            else:
                                stage_entry = {}
                        
                        if isinstance(stage_entry, dict) and "sampling_results" in stage_entry:
                            existing_samples = stage_entry["sampling_results"]
        
        # The base result counts as the first sample.
        # So, we have the base result + any previously generated samples.
        current_sample_count = 1 + len(existing_samples)
        
        entity_info = f" for {entity_id}" if entity_id else ""
        print(f"Stage {ctx.stage_name}{entity_info}: Found {len(existing_samples)} stored samples. With base result, we have {current_sample_count}/{num_samples} total.")

        if current_sample_count >= num_samples:
            print(f"✓ Already have enough samples, skipping.")
            return
        
        samples_needed = num_samples - current_sample_count
        print(f"Generating {samples_needed} additional samples...")
        
        new_samples = []
        base_prompt = load_prompt(ctx.prompt_path)

        # Get the schema key from the original module to create new ones.
        # This relies on the robust module factory architecture.
        schema_key = None
        if hasattr(ctx.module, 'module_spec') and hasattr(ctx.module.module_spec, 'schema_key'):
            schema_key = ctx.module.module_spec.schema_key
        else:
            # This block is a fallback for modules not created by the factory,
            # which shouldn't happen for grading stages in the current architecture,
            # but provides robustness.
            stage_to_schema = {
                'grading': 'relative_grading',
                'stage5': 'relative_grading',
                '3stage_grading': '3stage_grading',
                'stage3_grade': '3stage_grading',
                'absolute_grading': 'absolute_grading',
                'absolute_grade': 'absolute_grading',
                'absolute_grader': 'absolute_grading',
                'grading_with_error_analysis': 'grading_with_error_analysis'
            }
            schema_key = stage_to_schema.get(ctx.stage_name)
            
        if not schema_key:
            print(f"Warning: Could not determine schema key for stage '{ctx.stage_name}'. Skipping sampling.")
            return

        # Prepare the API config for the new module instances
        api_config = self.model_service.api_config.copy() if self.model_service.api_config else {}
        if sampling_temperature is not None:
            api_config['temperature'] = sampling_temperature

        # Generate the missing samples
        for i in range(samples_needed):
            sample_number = current_sample_count + i
            
            try:
                print(f"Generating sample {sample_number + 1}/{num_samples} for {ctx.stage_name}{entity_info}")
                
                # For random reference selection, each sample gets fresh randomness
                if ctx.stage_name == "stage3_grade" and ctx.stage_inputs.get("reference_selection") == "RANDOM":
                    full_prompt = ctx.format_fn(base_prompt)
                else:
                    full_prompt = ctx.format_fn(base_prompt)

                # Create a fresh module instance for each sample to ensure isolation
                fresh_module = module_factory.create_module(
                    schema_key,
                    self.model_name,
                    api_config,
                    self.full_config
                )
                
                # Generate the sample
                sample_result = fresh_module(prompt=full_prompt)
                new_samples.append(sample_result)

            except Exception as e:
                print(f"\n--- SAMPLING ERROR ---")
                print(f"Failed to generate sample {sample_number + 1}/{num_samples} for stage '{ctx.stage_name}'{entity_info}.")
                print(f"Problem ID: {self.current_problem_id}")
                print(f"Exception Type: {type(e).__name__}")
                print(f"Exception Details: {e}")
                print(f"Continuing to next sample...")
                print(f"----------------------\n")
                continue # Try to generate the next sample
        
        # Combine existing and new samples
        all_samples = existing_samples + new_samples
        
        # Store the updated sampling results
        if self.pysondb_manager and new_samples:
            try:
                self.pysondb_manager.save_sampling_results(
                    self.current_problem_id, stage_key, ctx.stage_inputs, all_samples, self.config_name, entity_id
                )
            except Exception as e:
                print(f"\n--- CACHE SAVE ERROR (SAMPLING) ---")
                print(f"Failed to save {len(new_samples)} new samples to the database for stage '{ctx.stage_name}'{entity_info}.")
                print(f"Problem ID: {self.current_problem_id}")
                print(f"Exception Type: {type(e).__name__}")
                print(f"Exception Details: {e}")
                print(f"-------------------------------------\n")

    def _get_entity_id_for_stage(self, stage_name: str, stage_inputs: Dict[str, Any], workflow_ctx: Dict[str, Any] = None) -> Optional[str]:
        """Determine the appropriate entity ID (S1, S2, C1, C2, etc.) for a stage."""
        # Stages that don't need entity separation
        if stage_name in ["clustering", "stage1"]:
            return None
        
        # Student-specific stages
        if stage_name in ["similarity", "stage2", "grading", "stage5", "3stage_grading", "stage3_grade", 
                         "absolute_grading", "absolute_grade", "grading_with_error_analysis", "error_propagation_analysis"]:
            # Get current student ID from workflow context first, then stage inputs, or default to S1
            if workflow_ctx and "current_student_id" in workflow_ctx:
                student_id = workflow_ctx["current_student_id"]
                # Debug print to verify student ID detection
                print(f"DEBUG: Using student ID '{student_id}' for stage '{stage_name}'")
                return student_id
            return stage_inputs.get("current_student_id", "S1")
        
        # Cluster-specific stages  
        elif stage_name in ["analysis", "stage3", "rubric", "stage4"]:
            # Get current cluster ID from workflow context first, then stage inputs
            if workflow_ctx and "current_cluster_id" in workflow_ctx:
                cluster_id = workflow_ctx["current_cluster_id"]
                print(f"DEBUG: Using cluster ID '{cluster_id}' from workflow context for stage '{stage_name}'")
                return cluster_id
            elif "current_cluster_id" in stage_inputs:
                cluster_id = stage_inputs["current_cluster_id"]
                print(f"DEBUG: Using cluster ID '{cluster_id}' from stage inputs for stage '{stage_name}'")
                return cluster_id
            else:
                # Try to determine from similarity result - check workflow context first, then stage inputs
                cluster_id = self._determine_cluster_id_from_context(workflow_ctx, stage_inputs)
                print(f"DEBUG: Determined cluster ID '{cluster_id}' from similarity for stage '{stage_name}'")
                return cluster_id
        
        return None

    def _determine_cluster_id_from_context(self, workflow_ctx: Dict[str, Any] = None, stage_inputs: Dict[str, Any] = None) -> str:
        """Determine cluster ID from workflow context or similarity results."""
        # Check workflow context first for similarity results
        if workflow_ctx and "similarity" in workflow_ctx:
            similarity_result = workflow_ctx["similarity"]
            if isinstance(similarity_result, dict) and "closest_rep_id" in similarity_result:
                closest_rep_id = similarity_result['closest_rep_id']
                # closest_rep_id might already have "C" prefix or be just a number
                if isinstance(closest_rep_id, str) and closest_rep_id.startswith('C'):
                    return closest_rep_id  # Already has C prefix
                else:
                    return f"C{closest_rep_id}"  # Add C prefix
        
        # Fallback to stage inputs
        if stage_inputs and "similarity" in stage_inputs:
            similarity_result = stage_inputs["similarity"]
            if isinstance(similarity_result, dict) and "closest_rep_id" in similarity_result:
                closest_rep_id = similarity_result['closest_rep_id']
                # closest_rep_id might already have "C" prefix or be just a number
                if isinstance(closest_rep_id, str) and closest_rep_id.startswith('C'):
                    return closest_rep_id  # Already has C prefix
                else:
                    return f"C{closest_rep_id}"  # Add C prefix
        
        # Default to C1
        return "C1"

    def _execute_stage(self, ctx: _StageContext, workflow_ctx: Dict[str, Any] = None):
        """Generic stage executor that handles caching, prompt building, and module invocation."""
        # Determine entity ID for this stage (pass full workflow context to access current_student_id)
        entity_id = self._get_entity_id_for_stage(ctx.stage_name, ctx.stage_inputs, workflow_ctx)
        
        stage_key = generate_unified_stage_key(ctx.stage_name, **ctx.cache_key_kwargs)
        if self._should_use_cache():
            cached = self.pysondb_manager.get_stage_result(self.current_problem_id, stage_key, ctx.stage_inputs, self.config_name, entity_id) if self.pysondb_manager else None
            if cached is not None:
                entity_info = f" for {entity_id}" if entity_id else ""
                print(f"Is final grader stage: {self._is_final_grader_stage(ctx.stage_name, stage_key)}")
                if self._is_final_grader_stage(ctx.stage_name, stage_key):
                    print(f"Running sampling for {ctx.stage_name}{entity_info} ({stage_key})")
                    self._run_sampling(ctx, cached, entity_id)
                
                return cached
        
        base_prompt = load_prompt(ctx.prompt_path)
        full_prompt = ctx.format_fn(base_prompt)
        
        try:
            if self.retrying:
                result = self.retrying(ctx.module, prompt=full_prompt)
            else:
                result = ctx.module(prompt=full_prompt)
            print(f"Result: {result}")
        except Exception as e:
            entity_info = f" for {entity_id}" if entity_id else ""
            print(f"\n--- ERROR ---")
            print(f"Error executing stage '{ctx.stage_name}'{entity_info}.")
            print(f"Stage Key: {stage_key}")
            print(f"Problem ID: {self.current_problem_id}")
            print(f"Config Name: {self.config_name}")
            print(f"Exception Type: {type(e).__name__}")
            print(f"Exception Details: {e}")
            print(f"-------------\n")
            raise  # Re-raise the exception to allow higher-level handlers to catch it if needed

        if self._should_save_cache():
            if self.pysondb_manager:
                self.pysondb_manager.save_stage_result(self.current_problem_id, stage_key, ctx.stage_inputs, result, self.config_name, entity_id)
                
                # Run sampling for final grader stages
                if self._is_final_grader_stage(ctx.stage_name, stage_key):
                    self._run_sampling(ctx, result, entity_id)
        
        return result

    def run_main_workflow(
        self,
        problem: str, student_solution: str, expert_solutions: List[str],
        solution_analysis_type: SolutionAnalysisType = SolutionAnalysisType.PLAIN,
        rubric_design_type: RubricDesignType = RubricDesignType.PLAIN,
        grader_type: GraderType = GraderType.FLEXIBLE,
        student_id: str = "S1"
    ) -> Dict:
        """Run the main 5-stage workflow."""
        self._validate_workflow_compatibility(solution_analysis_type, rubric_design_type)
        print("Starting 5-stage workflow...")
        ctx = {
            "problem": problem, "student_solution": student_solution, "expert_solutions": expert_solutions,
            "solution_analysis_type": solution_analysis_type, "rubric_design_type": rubric_design_type,
            "grader_type": grader_type, "current_student_id": student_id,
        }
        result_ctx = _Main5StageWorkflow(self, ctx).run()
        return {
            "workflow": WORKFLOW_TYPES["MAIN_5_STAGE"],
            "config": {"solution_analysis_type": solution_analysis_type.value, "rubric_design_type": rubric_design_type.value, "grader_type": grader_type.value},
            "grade": result_ctx.get("grading"),
            "matched_expert": result_ctx.get("similarity"),
        }

    def run_3stage_workflow(
        self,
        problem: str, student_solution: str, expert_solutions: List[str],
        reference_selection: ReferenceSelectionType = ReferenceSelectionType.MOST_SIMILAR,
        student_id: str = "S1"
    ) -> Dict:
        """
        Run the 3-stage workflow (similarity + direct grading).
        
        Args:
            problem: Problem statement
            student_solution: Student's solution
            expert_solutions: List of expert solutions
            reference_selection: Strategy for selecting reference solution
                - MOST_SIMILAR: Use the most similar expert solution (deterministic)
                - RANDOM: Use deterministic "random" selection based on problem_id (cacheable)
        
        Note: 
            When using RANDOM selection, the choice is deterministic based on problem_id,
            ensuring cache hits for repeated runs of the same problem. Different problems
            will get different random selections, but the same problem will always select
            the same "random" reference solution for consistent caching.
        """
        print("Starting 3-stage workflow...")
        ctx = {"problem": problem, "student_solution": student_solution, "expert_solutions": expert_solutions, "reference_selection": reference_selection, "current_student_id": student_id}
        result_ctx = _ThreeStageWorkflow(self, ctx).run()
        return {
            "workflow": WORKFLOW_TYPES["THREE_STAGE"],
            "matched_expert": result_ctx.get("similarity"),
            "reference_selection": {"strategy": reference_selection.value, "selected_cluster_id": result_ctx.get("selected_cluster_id")},
            "grade": result_ctx.get("3stage_grading"),
        }

    def run_absolute_grader(self, problem: str, student_solution: str, student_id: str = "S1") -> Dict:
        """Run the 1-stage absolute grader workflow."""
        print("Running 1-stage absolute grader...")
        ctx = {"problem": problem, "student_solution": student_solution, "current_student_id": student_id}
        result_ctx = _AbsoluteGraderWorkflow(self, ctx).run()
        return {"workflow": WORKFLOW_TYPES["ABSOLUTE_1_STAGE"], "grade": result_ctx.get("absolute_grading")}
        
    def run_6stage_workflow(
        self,
        problem: str, student_solution: str, expert_solutions: List[str],
        solution_analysis_type: SolutionAnalysisType = SolutionAnalysisType.PLAIN,
        rubric_design_type: RubricDesignType = RubricDesignType.PLAIN,
        student_id: str = "S1"
    ) -> Dict:
        """Run the new 6-stage workflow with error propagation analysis."""
        self._validate_workflow_compatibility(solution_analysis_type, rubric_design_type)
        print("Starting 6-stage workflow...")
        ctx = {
            "problem": problem, "student_solution": student_solution, "expert_solutions": expert_solutions,
            "solution_analysis_type": solution_analysis_type, "rubric_design_type": rubric_design_type,
            "current_student_id": student_id,
        }
        result_ctx = _SixStageWorkflow(self, ctx).run()
        return {
            "workflow": "main_6_stage",
            "config": {"solution_analysis_type": solution_analysis_type.value, "rubric_design_type": rubric_design_type.value},
            "grade": result_ctx.get("grading_with_error_analysis"),
            "matched_expert": result_ctx.get("similarity"),
            "error_analysis": result_ctx.get("error_propagation_analysis"),
        }

    def run_error_analysis_workflow(
        self,
        problem: str, tagged_solution: str, final_comments: str = "",
        correctness_label: Optional[str] = None,
        analysis_type: ErrorAnalysisType = ErrorAnalysisType.WITH_SCORE,
        student_id: str = "S1"
    ) -> Dict:
        """Run the error analysis workflow for tagged solutions."""
        print(f"Starting error analysis workflow ({analysis_type.value})...")
        ctx = {"problem": problem, "tagged_solution": tagged_solution, "final_comments": final_comments, "correctness_label": correctness_label, "analysis_type": analysis_type, "current_student_id": student_id}
        result_ctx = _ErrorAnalysisWorkflow(self, ctx).run()
        return {
            "workflow": WORKFLOW_TYPES["ERROR_ANALYSIS"],
            "analysis_type": analysis_type.value,
            "analysis": result_ctx.get("error_analysis"),
        }



    def _validate_workflow_compatibility(self, solution_analysis_type: SolutionAnalysisType, rubric_design_type: RubricDesignType) -> None:
        """Validate that analysis and rubric types are compatible."""
        if rubric_design_type == RubricDesignType.APPROACHABILITY and solution_analysis_type != SolutionAnalysisType.APPROACHABILITY:
            raise ValueError("Approachability-based rubric requires approachability-based analysis")
        if rubric_design_type == RubricDesignType.MILESTONE_APPROACHABILITY_HYBRID and solution_analysis_type != SolutionAnalysisType.APPROACHABILITY:
            raise ValueError("Milestone-approachability-hybrid rubric requires approachability-based analysis")
        if rubric_design_type in [RubricDesignType.PLAIN, RubricDesignType.DIFFICULTY, RubricDesignType.MILESTONE_BASED] and solution_analysis_type != SolutionAnalysisType.PLAIN:
            raise ValueError("Plain/Difficulty/Milestone-based rubric requires plain analysis")

    def _should_use_cache(self) -> bool:
        return self.cache_stages and self.pysondb_manager is not None and self.current_problem_id is not None

    def _should_save_cache(self) -> bool:
        return self.cache_stages and self.pysondb_manager is not None and self.current_problem_id is not None

    def clear_cache(self) -> None:
        if self.pysondb_manager: self.pysondb_manager.clear_stage_cache(self.config_name)

    def get_cache_info(self) -> Dict:
        if self.pysondb_manager: return self.pysondb_manager.get_stage_statistics()
        return {'cache_enabled': self.cache_stages, 'cached_stages': [], 'cache_size': 0} 