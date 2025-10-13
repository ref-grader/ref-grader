"""
Smart LLM Modules - Configuration-Driven Architecture

This module provides an intelligent, configuration-driven system for LLM modules.
All module behavior is automatically derived from schema configurations.
No hard-coding required - everything is discovered and generated dynamically.

Key Features:
- Auto-discovers schemas from config files
- Dynamically generates error responses based on schema structure
- Configurable modules that adapt to any schema
- Zero maintenance when adding new schemas
- Backward compatible with existing code
"""

import yaml
import json
import traceback
import demjson3
from pathlib import Path

from typing import Any, Dict, List, NamedTuple, Union
from dataclasses import dataclass
import dspy
from .predictors import create_custom_predict_module


# ============================================================================
# DYNAMIC MODULE SPECIFICATION & CONFIGURATION
# ============================================================================

class ModuleSpec(NamedTuple):
    """Specification for a configurable module."""
    name: str
    schema_key: str
    output_field: str
    error_response: Union[Dict, List, str]
    uses_structured_output: bool = True


class SchemaAnalyzer:
    """Analyzes schema structures to understand response patterns."""
    
    @staticmethod
    def analyze_response_type(schema: Dict[str, Any]) -> str:
        """Determine response type from schema."""
        response_schema = schema.get('response_schema', {})
        schema_type = response_schema.get('type', 'object')
        
        if schema_type == 'array':
            return 'array'
        elif 'properties' in response_schema:
            return 'object'
        else:
            return 'string'
    
    @staticmethod
    def extract_required_fields(schema: Dict[str, Any]) -> List[str]:
        """Extract required fields from schema."""
        response_schema = schema.get('response_schema', {})
        return response_schema.get('required', [])
    
    @staticmethod
    def detect_output_field(schema_key: str, schema: Dict[str, Any]) -> str:
        """Auto-detect appropriate output field name."""
        response_type = SchemaAnalyzer.analyze_response_type(schema)
        
        if 'analysis' in schema_key:
            return 'analysis_json' if response_type != 'string' else 'analysis'
        elif 'clustering' in schema_key:
            return 'clusters_json'
        elif 'similarity' in schema_key:
            return 'match_json'
        elif 'grader' in schema_key or 'grading' in schema_key:
            return 'grade_json'
        elif schema_key == 'rubric':
            return 'rubric'
        else:
            return 'response_json' if response_type != 'string' else 'response'


class SmartErrorResponseFactory:
    """Dynamically generates error responses based on schema analysis."""
    
    def __init__(self, schemas: Dict[str, Any]):
        self.schemas = schemas
        self._field_handlers = self._create_field_handlers()
    
    def _create_field_handlers(self) -> Dict[str, callable]:
        """Create mapping of field patterns to handler functions."""
        return {
            'overall_assessment': self._handle_overall_assessment,
            'error_arrays': self._handle_error_arrays,
            'analysis_fields': self._handle_analysis_fields,
            'evaluation_fields': self._handle_evaluation_fields,
            'similarity_fields': self._handle_similarity_fields,
        }
    
    def create_error_response(self, schema_key: str) -> Union[Dict, List, str]:
        """Generate appropriate error response based on schema structure."""
        if schema_key not in self.schemas:
            return "No schema found for error response generation"
        
        schema = self.schemas[schema_key]
        response_type = SchemaAnalyzer.analyze_response_type(schema)
        
        if response_type == 'array':
            return []
        elif response_type == 'string':
            return "No response available due to system error"
        else:
            return self._create_object_error_response(schema_key, schema)
    
    def _create_object_error_response(self, schema_key: str, schema: Dict[str, Any]) -> Dict:
        """Create object-type error response using strategy pattern."""
        response_schema = schema.get('response_schema', {})
        properties = response_schema.get('properties', {})
        
        error_response = {}
        
        # Apply all applicable handlers
        for handler_name, handler_func in self._field_handlers.items():
            handler_result = handler_func(properties)
            if handler_result:
                error_response.update(handler_result)
        
        return error_response
    
    def _handle_overall_assessment(self, properties: Dict[str, Any]) -> Dict:
        """Handle overall_assessment field with different assessment types."""
        if 'overall_assessment' not in properties:
            return {}
        
        assessment_props = properties['overall_assessment'].get('properties', {})
        assessment = {}
        
        # Assessment type strategies
        assessment_strategies = {
            'score': {
                'score': 0,
                'rationale': "No response received from the model"
            },
            'inferred_correctness_score': {
                'inferred_correctness_score': "0",
                'justification_for_score': "No response received from the model"
            },
            'inferred_correctness_label': {
                'inferred_correctness_label': "Incorrect",
                'justification_for_label': "No response received from the model"
            },
            'correctness_alignment': {
                'correctness_alignment': "Unable to verify due to system error"
            }
        }
        
        # Apply the first matching strategy
        for key, strategy in assessment_strategies.items():
            if key in assessment_props:
                assessment.update(strategy)
                break
        
        # Add optional common fields
        optional_fields = {
            'key_issues_summary': ["System Error: Empty response from language model"],
            'comments_verification': "Unable to verify due to empty response"
        }
        
        for field, default_value in optional_fields.items():
            if field in assessment_props:
                assessment[field] = default_value
        
        return {'overall_assessment': assessment} if assessment else {}
    
    def _handle_error_arrays(self, properties: Dict[str, Any]) -> Dict:
        """Handle error analysis array fields."""
        error_array_fields = [
            'tagged_errors', 'additional_untagged_errors', 
            'independent_untagged_errors'
        ]
        
        result = {}
        for field in error_array_fields:
            if field in properties:
                result[field] = []
        
        return result
    
    def _handle_analysis_fields(self, properties: Dict[str, Any]) -> Dict:
        """Handle various analysis field types."""
        analysis_field_mappings = {
            'step_by_step_analysis': ["No analysis available due to empty response"],
            'identified_errors': [{
                "type": "System Error",
                "description": "Empty response from language model",
                "location": "N/A"
            }],
            'substep_error_analysis': [{
                "type": "System Error", 
                "description": "Empty response from language model",
                "location": "N/A"
            }]
        }
        
        result = {}
        for field, default_value in analysis_field_mappings.items():
            if field in properties:
                result[field] = default_value
        
        # Handle dynamic analysis fields
        dynamic_analysis_fields = [
            'solution_structure_analysis', 'cross_solution_consistency',
            'error_propagation_analysis', 'rubric_milestone_assessment'
        ]
        
        for field in dynamic_analysis_fields:
            if field in properties:
                result[field] = f"No {field.replace('_', ' ')} available due to empty response"
        
        return result
    
    def _handle_evaluation_fields(self, properties: Dict[str, Any]) -> Dict:
        """Handle evaluation and feedback fields."""
        evaluation_fields = ['clarity_structure_notation', 'constructive_feedback']
        
        result = {}
        for field in evaluation_fields:
            if field in properties:
                result[field] = f"Unable to evaluate {field.replace('_', ' ')} due to empty response"
        
        return result
    
    def _handle_similarity_fields(self, properties: Dict[str, Any]) -> Dict:
        """Handle similarity assessment specific fields."""
        if 'closest_rep_id' not in properties:
            return {}
        
        result = {
            "closest_rep_id": "unknown",
            "similarity_score": 0.0,
            "reasoning": "No response received from the model"
        }
        
        # Handle justification field for similarity
        if 'justification' in properties:
            result['justification'] = "No response received from the model"
        
        return result


class ConfigurationLoader:
    """Loads and processes configuration files."""
    
    @staticmethod
    def load_schemas() -> Dict[str, Any]:
        """Load all schemas from configuration files."""
        config_path = Path("config")
        schemas_file = config_path / "schemas.yaml"
        
        if not schemas_file.exists():
            raise FileNotFoundError(f"Schemas file not found: {schemas_file}")
        
        try:
            with open(schemas_file, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            
            return config.get('schemas', {})
        except Exception as e:
            print(f"Warning: Could not load schemas from {schemas_file}: {e}")
            return {}


class ConfigurableModule(dspy.Module):
    """Configurable module that adapts behavior based on module specification."""
    
    def __init__(self, module_spec: ModuleSpec, model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
        super().__init__()
        self.module_spec = module_spec
        self.model_name = model_name
        self.api_config = api_config
        self.full_config = full_config or {}
        
        # Resolve schema using the spec
        schema = self._resolve_schema()
        
        self.predictor = create_custom_predict_module(
            input_field="prompt",
            output_field=module_spec.output_field,
            model_name=model_name,
            thinking_budget=api_config.get('thinking_budget'),
            structured_output_config=schema,
            use_structured_output=module_spec.uses_structured_output
        )
    
    def _resolve_schema(self) -> Dict[str, Any]:
        """Resolve schema configuration."""
        if ('schemas' in self.full_config and 
            self.module_spec.schema_key in self.full_config['schemas']):
            return self.full_config['schemas'][self.module_spec.schema_key]
        return None
    
    def forward(self, prompt: str) -> Union[Dict, List, str]:
        """Forward implementation using module specification."""
        prediction = self.predictor(prompt=prompt)
        output_field = self.module_spec.output_field
        
        if not hasattr(prediction, output_field) or not getattr(prediction, output_field):
            return self.module_spec.error_response
        
        else:
            # For structured outputs, parse the JSON
            output_data = getattr(prediction, self.module_spec.output_field)

            print("self._resolve_schema():", self._resolve_schema())
            if self._resolve_schema():
            
                try:
                    # Use the robust demjson3 library to handle non-compliant JSON from the LLM.
                    return demjson3.decode(output_data)
                except demjson3.JSONDecodeError as e:
                    print(f"\n--- JSON PARSE ERROR ---")
                    print(f"Failed to parse JSON for module '{self.module_spec.name}'. Even robust parser failed.")
                    print(f"Error: {e}")
                    print("\n--- STACK TRACE ---")
                    traceback.print_exc()
                    print("\n--- RAW LLM OUTPUT (REPR) ---")
                    print(repr(output_data))
                    print("------------------------\n")
                    
                    print(f"Warning: Returning error response for '{self.module_spec.name}'.")
                    raise demjson3.JSONDecodeError(f"Failed to parse JSON for module '{self.module_spec.name}'. Even robust parser failed.")
            else:
                return output_data
    


class ModuleFactory:
    """Factory for creating and managing LLM modules."""
    
    def __init__(self):
        self.schemas = ConfigurationLoader.load_schemas()
        self.error_factory = SmartErrorResponseFactory(self.schemas)
        self._module_specs = self._discover_module_specs()
    
    def _discover_module_specs(self) -> Dict[str, ModuleSpec]:
        """Discover available module specifications from schemas."""
        specs = {}
        
        for schema_key, schema in self.schemas.items():
            output_field = SchemaAnalyzer.detect_output_field(schema_key, schema)
            error_response = self.error_factory.create_error_response(schema_key)
            uses_structured = SchemaAnalyzer.analyze_response_type(schema) != 'string'
            
            spec = ModuleSpec(
                name=self._generate_module_name(schema_key),
                schema_key=schema_key,
                output_field=output_field,
                error_response=error_response,
                uses_structured_output=uses_structured
            )
            specs[schema_key] = spec
        
        return specs
    
    def _generate_module_name(self, schema_key: str) -> str:
        """Generate appropriate module class name from schema key."""
        # Convert snake_case to PascalCase and add Module suffix
        words = schema_key.split('_')
        name = ''.join(word.capitalize() for word in words) + 'Module'
        return name
    
    def create_module(self, schema_key: str, model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None) -> ConfigurableModule:
        """Create a module instance for the given schema."""
        if schema_key not in self._module_specs:
            available = list(self._module_specs.keys())
            raise ValueError(f"Unknown schema '{schema_key}'. Available: {available}")
        
        spec = self._module_specs[schema_key]
        return ConfigurableModule(spec, model_name, api_config, full_config)
    
    def get_available_modules(self) -> List[str]:
        """Get list of available module schema keys."""
        return list(self._module_specs.keys())
    
    def get_module_spec(self, schema_key: str) -> ModuleSpec:
        """Get module specification for given schema."""
        if schema_key not in self._module_specs:
            raise ValueError(f"Unknown schema: {schema_key}")
        return self._module_specs[schema_key]
    
    def refresh_schemas(self):
        """Reload schemas and refresh module specifications."""
        self.schemas = ConfigurationLoader.load_schemas()
        self.error_factory = SmartErrorResponseFactory(self.schemas)
        self._module_specs = self._discover_module_specs()


# Global factory instance for easy access
module_factory = ModuleFactory()


# ============================================================================
# BACKWARD COMPATIBILITY - Convenience functions for existing code
# ============================================================================

def SolutionClusteringModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Stage 1: Cluster expert solutions by similarity."""
    return module_factory.create_module('clustering', model_name, api_config, full_config)


def SimilarityAssessmentModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Stage 2: Assess similarity between student and expert solutions."""
    return module_factory.create_module('similarity', model_name, api_config, full_config)


def SolutionAnalysisModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Stage 3: Analyze solution approach and strategic insights."""
    # This doesn't have a dedicated schema, so we'll create a spec manually
    spec = ModuleSpec(
        name="SolutionAnalysisModule",
        schema_key="analysis",
        output_field="analysis",
        error_response="No analysis available due to empty response",
        uses_structured_output=False
    )
    return ConfigurableModule(spec, model_name, api_config, full_config)


def RubricDesignModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Stage 4: Design grading rubric based on problem and analysis."""
    # This doesn't have a dedicated schema, so we'll create a spec manually
    spec = ModuleSpec(
        name="RubricDesignModule",
        schema_key="rubric",
        output_field="rubric",
        error_response="No rubric available due to empty response",
        uses_structured_output=False
    )
    return ConfigurableModule(spec, model_name, api_config, full_config)


def RelativeGradingModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Stage 5: Grade student solution using provided rubric."""
    return module_factory.create_module('relative_grader', model_name, api_config, full_config)


def StrictGradingModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Stage 5: Grade student solution using strict grading criteria."""
    return module_factory.create_module('strict_grader', model_name, api_config, full_config)


def AbsoluteGradingModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Absolute grader: Grade student solution without expert reference."""
    # This uses default schema, so we'll create a spec manually with grading error response
    error_response = {
        "overall_assessment": {
            "score": 0,
            "rationale": "No response received from the model"
        },
        "step_by_step_analysis": ["No analysis available due to empty response"],
        "identified_errors": [{
            "type": "System Error",
            "description": "Empty response from language model",
            "location": "N/A"
        }],
        "clarity_structure_notation": "Unable to evaluate due to empty response",
        "constructive_feedback": "Please try again or check the model configuration"
    }
    
    spec = ModuleSpec(
        name="AbsoluteGradingModule",
        schema_key="absolute_grader",
        output_field="grade_json",
        error_response=error_response,
        uses_structured_output=True
    )
    return ConfigurableModule(spec, model_name, api_config, full_config)


def ThreeStageGradingModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """3-stage grader: Grade using similar expert solution as reference."""
    return module_factory.create_module('relative_grader_without_rubrics', model_name, api_config, full_config)


def ErrorAnalysisWithScoreModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Error Analysis: Analyze tagged solutions and infer numerical score (0-7)."""
    return module_factory.create_module('error_analysis_with_score', model_name, api_config, full_config)


def ErrorAnalysisInferredLabelModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Error Analysis: Analyze tagged solutions and infer correctness label."""
    return module_factory.create_module('error_analysis_inferred_label', model_name, api_config, full_config)


def ErrorAnalysisWithLabelModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Error Analysis: Analyze tagged solutions and verify given correctness label."""
    return module_factory.create_module('error_analysis_with_label', model_name, api_config, full_config)


def ExplicitErrorAnalysisGradingModule(model_name: str, api_config: Dict[str, Any], full_config: Dict[str, Any] = None):
    """Stage 5: Grade student solution using explicit error analysis framework."""
    return module_factory.create_module('explicit_error_analysis', model_name, api_config, full_config)


# ============================================================================
# UTILITY FUNCTIONS - For debugging and introspection
# ============================================================================

def get_available_modules() -> List[str]:
    """Get list of all available module schema keys."""
    return module_factory.get_available_modules()


def get_module_info(schema_key: str) -> Dict[str, Any]:
    """Get detailed information about a module."""
    try:
        spec = module_factory.get_module_spec(schema_key)
        return {
            "name": spec.name,
            "schema_key": spec.schema_key,
            "output_field": spec.output_field,
            "uses_structured_output": spec.uses_structured_output,
            "error_response_type": type(spec.error_response).__name__
        }
    except ValueError as e:
        return {"error": str(e)}


def refresh_module_configurations():
    """Reload configurations from files (useful for development)."""
    module_factory.refresh_schemas()


def debug_schema_analysis(schema_key: str) -> Dict[str, Any]:
    """Debug information about schema analysis for a given key."""
    if schema_key not in module_factory.schemas:
        return {"error": f"Schema '{schema_key}' not found"}
    
    schema = module_factory.schemas[schema_key]
    return {
        "schema_key": schema_key,
        "response_type": SchemaAnalyzer.analyze_response_type(schema),
        "output_field": SchemaAnalyzer.detect_output_field(schema_key, schema),
        "required_fields": SchemaAnalyzer.extract_required_fields(schema),
        "generated_error_response": module_factory.error_factory.create_error_response(schema_key)
    } 