"""
DSPY Predictors

Custom prediction modules with API-specific configurations for different LLM providers.
"""

import dspy
from typing import Dict, Any, Optional
from omegaconf import DictConfig, OmegaConf


def create_custom_predict_module(
    input_field: str, 
    output_field: str, 
    model_name: str,
    thinking_budget: Optional[int] = None,
    structured_output_config: Optional[Dict[str, Any]] = None,
    use_structured_output: bool = False
):
    """
    Create a custom DSPy predict module with API-specific configurations.
    
    Args:
        input_field: Name of the input field
        output_field: Name of the output field
        model_name: Name of the model being used
        thinking_budget: Thinking budget for Gemini models
        structured_output_config: Structured output configuration
        use_structured_output: Whether to use structured output for this specific call
        
    Returns:
        Configured DSPy prediction module
    """
    if "gemini" in model_name and (thinking_budget is not None or (use_structured_output and structured_output_config)):
        # For Gemini with custom configurations
        class CustomGeminiModule(dspy.Module):
            def __init__(self, thinking_budget=None, structured_output=None):
                super().__init__()
                self.thinking_budget = thinking_budget
                # Convert DictConfig to regular dict to avoid DictConfig errors
                if isinstance(structured_output, DictConfig):
                    self.structured_output = OmegaConf.to_container(structured_output, resolve=True)
                else:
                    self.structured_output = structured_output
                self.model_name = model_name
                self.input_field = input_field
                self.output_field = output_field
            
            def _clean_schema_for_gemini(self, schema):
                """Remove properties not supported by Gemini API from schema."""
                if not isinstance(schema, dict):
                    return schema
                
                # Create a deep copy to avoid modifying the original
                import copy
                cleaned = copy.deepcopy(schema)
                
                # Remove unsupported properties
                unsupported_props = ['additionalProperties', 'definitions', '$schema', '$id']
                
                def clean_recursive(obj):
                    if isinstance(obj, dict):
                        # Remove unsupported properties at this level
                        for prop in unsupported_props:
                            obj.pop(prop, None)
                        
                        # Recursively clean nested objects
                        for key, value in obj.items():
                            obj[key] = clean_recursive(value)
                    elif isinstance(obj, list):
                        # Clean list items
                        obj = [clean_recursive(item) for item in obj]
                    
                    return obj
                
                return clean_recursive(cleaned)
            
            def forward(self, **kwargs):
                # Get the input prompt
                input_value = kwargs.get(self.input_field, "")
                
                # Custom Gemini API call with configurations
                if self.thinking_budget is not None or self.structured_output:
                    try:
                        from google import genai
                        from google.genai import types
                        
                        client = genai.Client()
                        
                        # Prepare config
                        config_kwargs = {}
                        
                        # Add thinking config if specified
                        if self.thinking_budget is not None:
                            config_kwargs['thinking_config'] = types.ThinkingConfig(
                                thinking_budget=self.thinking_budget
                            )
                        
                        # Add structured output config if specified
                        if self.structured_output:
                            # Use the proper Gemini API structured output format
                            config_kwargs['response_mime_type'] = self.structured_output.get('response_mime_type', 'application/json')
                            
                            if 'response_schema' in self.structured_output:
                                # Convert our schema format to Gemini's expected format
                                schema_dict = self.structured_output['response_schema']
                                # Clean schema to remove properties not supported by Gemini API
                                cleaned_schema = self._clean_schema_for_gemini(schema_dict)
                                config_kwargs['response_schema'] = cleaned_schema
                        config = types.GenerateContentConfig(**config_kwargs)
                        response = client.models.generate_content(
                            model=self.model_name,
                            contents=input_value,
                            config=config
                        )
                        
                        # Return in DSPy format
                        result = dspy.Prediction()
                        setattr(result, self.output_field, response.text)
                        return result
                    except ImportError:
                        print("Warning: google.genai not available, falling back to standard DSPy predict")
                        return dspy.Predict(f"{self.input_field} -> {self.output_field}")(**kwargs)
                    except Exception as e:
                        print(f"Error with custom Gemini API call: {e}")
                        print("Falling back to standard DSPy predict")
                        return dspy.Predict(f"{self.input_field} -> {self.output_field}")(**kwargs)
                else:
                    # Fall back to standard DSPy predict
                    return dspy.Predict(f"{self.input_field} -> {self.output_field}")(**kwargs)
        
        return CustomGeminiModule(
            thinking_budget=thinking_budget,
            structured_output=structured_output_config if use_structured_output else None
        )
    else:
        # Standard DSPy predict for other models or basic configurations
        return dspy.Predict(f"{input_field} -> {output_field}")


class ModelConfigurablePredictModule(dspy.Module):
    """Base class for model-configurable prediction modules."""
    
    def __init__(self, signature: str, model_name: str, api_config: Dict[str, Any]):
        super().__init__()
        self.signature = signature
        self.model_name = model_name
        # Convert DictConfig to regular dict to avoid DictConfig errors
        if isinstance(api_config, DictConfig):
            self.api_config = OmegaConf.to_container(api_config, resolve=True)
        else:
            self.api_config = api_config
        self.predictor = self._create_predictor()
    
    def _create_predictor(self):
        """Create the appropriate predictor based on model configuration."""
        thinking_budget = self.api_config.get('thinking_budget')
        structured_output_config = self.api_config.get('structured_output')
        
        # Determine if this stage needs structured output
        use_structured_output = self._needs_structured_output()
        
        input_field, output_field = self.signature.split(' -> ')
        
        return create_custom_predict_module(
            input_field=input_field,
            output_field=output_field,
            model_name=self.model_name,
            thinking_budget=thinking_budget,
            structured_output_config=structured_output_config,
            use_structured_output=use_structured_output
        )
    
    def _needs_structured_output(self) -> bool:
        """Override in subclasses to specify when structured output is needed."""
        return False
    
    def forward(self, **kwargs):
        """Forward pass through the predictor."""
        return self.predictor(**kwargs)


class StructuredOutputPredictModule(ModelConfigurablePredictModule):
    """Prediction module that always uses structured output."""
    
    def _needs_structured_output(self) -> bool:
        return True


class PlainTextPredictModule(ModelConfigurablePredictModule):
    """Prediction module that never uses structured output."""
    
    def _needs_structured_output(self) -> bool:
        return False 