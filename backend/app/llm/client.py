"""
LLM Client for Text-to-SQL Generation.
Supports both AirLLM (for large models) and standard Transformers (for local testing).
"""

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

# Try to detect which backend to use
USE_AIRLLM = os.environ.get("USE_AIRLLM", "false").lower() == "true"


class LLMClient:
    """
    LLM client for text-to-SQL generation.
    Uses HuggingFace Transformers by default, AirLLM for very large models.
    """
    
    def __init__(
        self,
        model_name: str,
        fallback_model: str,
        compression: Optional[str] = "4bit",
        shards_path: Optional[str] = None,
        hf_token: Optional[str] = None,
        max_length: int = 2048
    ):
        """
        Initialize the LLM client.
        
        Args:
            model_name: HuggingFace model ID
            fallback_model: Fallback model if primary fails
            compression: Compression level ('4bit', '8bit', or None)
            shards_path: Path to save model shards (for AirLLM)
            hf_token: HuggingFace token for gated models
            max_length: Maximum input length
        """
        self.model_name = model_name
        self.fallback_model = fallback_model
        self.compression = compression
        self.shards_path = shards_path
        self.hf_token = hf_token
        self.max_length = max_length
        
        self.model = None
        self.tokenizer = None
        self.pipeline = None
        self._initialized = False
        self._active_model = None
        self._use_airllm = USE_AIRLLM
    
    def initialize(self) -> bool:
        """
        Initialize the LLM model.
        
        Returns:
            True if initialization successful
        """
        if self._initialized:
            return True
        
        logger.info(f"Initializing LLM with model: {self.model_name}")
        logger.info(f"Backend: {'AirLLM' if self._use_airllm else 'Transformers'}")
        
        if self._use_airllm:
            return self._init_airllm()
        else:
            return self._init_transformers()
    
    def _init_transformers(self) -> bool:
        """Initialize using standard HuggingFace Transformers."""
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline
            
            logger.info("Loading model with Transformers...")
            
            # Determine device
            if torch.cuda.is_available():
                device = "cuda"
            elif hasattr(torch.backends, 'mps') and torch.backends.mps.is_available():
                device = "mps"
            else:
                device = "cpu"
            
            logger.info(f"Using device: {device}")
            
            # Load tokenizer
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.model_name,
                token=self.hf_token,
                trust_remote_code=True
            )
            
            # Load model with quantization if specified
            model_kwargs = {
                "token": self.hf_token,
                "trust_remote_code": True,
                "low_cpu_mem_usage": True,
            }
            
            # Set device map based on available hardware
            if device == "cuda":
                model_kwargs["device_map"] = "auto"
                if self.compression == "4bit":
                    try:
                        from transformers import BitsAndBytesConfig
                        model_kwargs["quantization_config"] = BitsAndBytesConfig(
                            load_in_4bit=True,
                            bnb_4bit_compute_dtype=torch.float16
                        )
                    except ImportError:
                        logger.warning("bitsandbytes not available, skipping 4-bit quantization")
            else:
                model_kwargs["torch_dtype"] = torch.float16 if device == "mps" else torch.float32
            
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_name,
                **model_kwargs
            )
            
            # Move to device if not using device_map
            if device != "cuda" and not hasattr(self.model, 'hf_device_map'):
                self.model = self.model.to(device)
            
            self._device = device
            self._active_model = self.model_name
            self._initialized = True
            
            logger.info(f"Model {self.model_name} initialized successfully!")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize model {self.model_name}: {e}")
            
            # Try fallback model
            if self.model_name != self.fallback_model:
                logger.info(f"Trying fallback model: {self.fallback_model}")
                self.model_name = self.fallback_model
                return self._init_transformers()
            
            raise
    
    def _init_airllm(self) -> bool:
        """Initialize using AirLLM for large model support."""
        import platform
        import torch
        
        try:
            # AirLLM has issues with MLX on some macOS versions
            # Detect and use appropriate backend
            is_mac_arm = platform.system() == "Darwin" and platform.machine() == "arm64"
            
            logger.info(f"Platform: {platform.system()} {platform.machine()}")
            logger.info(f"CUDA available: {torch.cuda.is_available()}")
            logger.info(f"MPS available: {hasattr(torch.backends, 'mps') and torch.backends.mps.is_available()}")
            
            # For macOS ARM, prefer using standard transformers with MPS
            # AirLLM MLX can have stability issues
            if is_mac_arm and not torch.cuda.is_available():
                logger.info("Detected Apple Silicon without CUDA - using Transformers with MPS for stability")
                self._use_airllm = False
                return self._init_transformers()
            
            from airllm import AutoModel
            
            logger.info("Loading model with AirLLM...")
            
            kwargs = {
                'profiling_mode': False,  # Disable for production
            }
            if self.compression:
                kwargs['compression'] = self.compression
            if self.shards_path:
                kwargs['layer_shards_saving_path'] = self.shards_path
            if self.hf_token:
                kwargs['hf_token'] = self.hf_token
            
            # Force CUDA if available, otherwise CPU
            if torch.cuda.is_available():
                logger.info("Using CUDA for AirLLM")
            else:
                logger.info("Using CPU for AirLLM (no CUDA)")
            
            self.model = AutoModel.from_pretrained(
                self.model_name,
                **kwargs
            )
            
            self.tokenizer = self.model.tokenizer
            self._device = "cuda" if torch.cuda.is_available() else "cpu"
            self._active_model = self.model_name
            self._initialized = True
            
            logger.info(f"Model {self.model_name} initialized successfully with AirLLM!")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize model {self.model_name} with AirLLM: {e}")
            logger.info("Falling back to standard Transformers...")
            
            # Fall back to transformers
            self._use_airllm = False
            return self._init_transformers()
    
    def generate(
        self,
        prompt: str,
        max_new_tokens: int = 500,
        temperature: float = 0.0,
        **kwargs
    ) -> str:
        """
        Generate text completion from prompt.
        
        Args:
            prompt: Input prompt
            max_new_tokens: Maximum tokens to generate
            temperature: Sampling temperature (0 = deterministic)
            **kwargs: Additional generation arguments
            
        Returns:
            Generated text
        """
        if not self._initialized:
            raise RuntimeError("Model not initialized. Call initialize() first.")
        
        logger.debug(f"Generating with prompt length: {len(prompt)}")
        
        if self._use_airllm:
            return self._generate_airllm(prompt, max_new_tokens, temperature, **kwargs)
        else:
            return self._generate_transformers(prompt, max_new_tokens, temperature, **kwargs)
    
    def _generate_transformers(
        self,
        prompt: str,
        max_new_tokens: int,
        temperature: float,
        **kwargs
    ) -> str:
        """Generate using standard Transformers."""
        import torch
        
        # Tokenize input
        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=self.max_length,
            padding=False
        )
        
        # Move to device
        device = self._device
        if device == "cuda":
            inputs = {k: v.cuda() for k, v in inputs.items()}
        elif device == "mps":
            inputs = {k: v.to("mps") for k, v in inputs.items()}
        
        # Generate
        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=(temperature > 0),
                temperature=temperature if temperature > 0 else None,
                pad_token_id=self.tokenizer.eos_token_id,
                **kwargs
            )
        
        # Decode output (only the new tokens)
        generated = outputs[0][inputs['input_ids'].shape[1]:]
        output = self.tokenizer.decode(generated, skip_special_tokens=True)
        
        return output.strip()
    
    def _generate_airllm(
        self,
        prompt: str,
        max_new_tokens: int,
        temperature: float,
        **kwargs
    ) -> str:
        """Generate using AirLLM."""
        import torch
        
        input_tokens = self.tokenizer(
            [prompt],
            return_tensors="pt",
            return_attention_mask=False,
            truncation=True,
            max_length=self.max_length,
            padding=False
        )
        
        input_ids = input_tokens['input_ids']
        
        if torch.cuda.is_available():
            input_ids = input_ids.cuda()
        
        generation_output = self.model.generate(
            input_ids,
            max_new_tokens=max_new_tokens,
            use_cache=True,
            return_dict_in_generate=True,
            do_sample=(temperature > 0),
            temperature=temperature if temperature > 0 else None,
            **kwargs
        )
        
        output = self.tokenizer.decode(
            generation_output.sequences[0],
            skip_special_tokens=True
        )
        
        if output.startswith(prompt):
            output = output[len(prompt):]
        
        return output.strip()
    
    @property
    def is_initialized(self) -> bool:
        """Check if model is initialized."""
        return self._initialized
    
    @property
    def active_model(self) -> Optional[str]:
        """Get the currently active model name."""
        return self._active_model
    
    def get_model_info(self) -> dict:
        """Get information about the loaded model."""
        import torch
        return {
            "model_name": self._active_model,
            "compression": self.compression,
            "initialized": self._initialized,
            "backend": "airllm" if self._use_airllm else "transformers",
            "device": getattr(self, '_device', 'unknown'),
            "cuda_available": torch.cuda.is_available(),
            "mps_available": hasattr(torch.backends, 'mps') and torch.backends.mps.is_available()
        }
