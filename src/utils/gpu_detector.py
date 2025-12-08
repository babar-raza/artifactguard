"""
GPU detection utilities for the Auto-Fix System.

Detects CUDA availability and GPU capabilities for optimal model routing.
"""

import logging
import subprocess
from typing import Dict, Optional, Any

logger = logging.getLogger(__name__)


class GPUDetector:
    """
    GPU detector for identifying CUDA availability and capabilities.

    Detects GPU presence, CUDA support, and provides information for
    model routing and resource allocation decisions.

    DOCGEN:
    Purpose: Detect and report GPU availability and capabilities for model routing
    Usage: Instantiate once at startup to check GPU availability and capabilities
    Context: Enables GPU-accelerated inference when available, falls back to CPU
    Dependencies: subprocess, logging
    Returns: GPUDetector instance with cached GPU information
    """

    def __init__(self):
        """
        Initialize GPU detector and cache GPU information.

        DOCGEN:
        Purpose: Initialize detector and perform GPU capability detection
        Usage: Called once at system startup to determine GPU availability
        Context: Caches GPU information to avoid repeated detection overhead
        Dependencies: None
        Returns: None (initializes instance state with GPU info)
        """
        self._gpu_available = None
        self._gpu_info = None
        self._detect_gpu()

    def _detect_gpu(self) -> None:
        """
        Detect GPU availability and capabilities.

        DOCGEN:
        Purpose: Perform actual GPU detection using multiple methods (PyTorch, nvidia-smi)
        Usage: Called during initialization to populate GPU information cache
        Context: Tries PyTorch CUDA first, falls back to nvidia-smi, then CPU-only
        Dependencies: subprocess, optional torch
        Returns: None (updates instance state with detection results)
        """
        # Try PyTorch CUDA detection first
        try:
            import torch
            self._gpu_available = torch.cuda.is_available()
            if self._gpu_available:
                self._gpu_info = {
                    'device': 'cuda',
                    'device_name': torch.cuda.get_device_name(0),
                    'device_count': torch.cuda.device_count(),
                    'cuda_version': torch.version.cuda,
                    'memory_allocated': torch.cuda.memory_allocated(0),
                    'memory_reserved': torch.cuda.memory_reserved(0),
                }
                logger.info(f"GPU detected: {self._gpu_info['device_name']}")
                return
        except ImportError:
            logger.debug("PyTorch not available, trying nvidia-smi")
        except Exception as e:
            logger.warning(f"PyTorch CUDA detection failed: {e}")

        # Fallback to nvidia-smi
        try:
            result = subprocess.run(
                ['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader'],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                gpu_info_line = result.stdout.strip().split('\n')[0]
                gpu_name, gpu_memory = gpu_info_line.split(',')
                self._gpu_available = True
                self._gpu_info = {
                    'device': 'cuda',
                    'device_name': gpu_name.strip(),
                    'total_memory': gpu_memory.strip(),
                    'device_count': len(result.stdout.strip().split('\n'))
                }
                logger.info(f"GPU detected via nvidia-smi: {self._gpu_info['device_name']}")
                return
        except FileNotFoundError:
            logger.debug("nvidia-smi not found")
        except Exception as e:
            logger.warning(f"nvidia-smi detection failed: {e}")

        # No GPU available
        self._gpu_available = False
        self._gpu_info = {
            'device': 'cpu',
            'device_name': 'CPU',
            'device_count': 0
        }
        logger.info("No GPU detected, using CPU")

    def is_available(self) -> bool:
        """
        Check if GPU is available.

        DOCGEN:
        Purpose: Return whether CUDA-capable GPU is available
        Usage: Call before GPU-intensive operations to determine device routing
        Context: Used by model router to decide CPU vs GPU execution path
        Dependencies: None (uses cached detection results)
        Returns: True if GPU available, False otherwise
        """
        return self._gpu_available

    def get_device(self) -> str:
        """
        Get the recommended device string for model inference.

        DOCGEN:
        Purpose: Return device identifier for PyTorch/model operations ('cuda' or 'cpu')
        Usage: Pass to model loading functions to specify execution device
        Context: Abstracts device selection based on GPU availability
        Dependencies: None (uses cached detection results)
        Returns: 'cuda' if GPU available, 'cpu' otherwise
        """
        return self._gpu_info.get('device', 'cpu')

    def get_info(self) -> Dict[str, Any]:
        """
        Get detailed GPU information.

        DOCGEN:
        Purpose: Return comprehensive dictionary of GPU capabilities and status
        Usage: Call for diagnostic logging or configuration decisions
        Context: Provides detailed info for telemetry and debugging
        Dependencies: None (uses cached detection results)
        Returns: Dictionary with device name, count, memory, and other GPU details
        """
        return self._gpu_info.copy()

    def get_memory_info(self) -> Optional[Dict[str, int]]:
        """
        Get GPU memory usage information (if available).

        DOCGEN:
        Purpose: Return current GPU memory allocation and reservation stats
        Usage: Call to monitor GPU memory usage for resource management
        Context: Only available when PyTorch is installed and CUDA is available
        Dependencies: PyTorch (optional)
        Returns: Dictionary with memory_allocated and memory_reserved, or None if unavailable
        """
        if not self._gpu_available:
            return None

        try:
            import torch
            return {
                'memory_allocated': torch.cuda.memory_allocated(0),
                'memory_reserved': torch.cuda.memory_reserved(0),
                'max_memory_allocated': torch.cuda.max_memory_allocated(0),
                'max_memory_reserved': torch.cuda.max_memory_reserved(0),
            }
        except ImportError:
            return None
        except Exception as e:
            logger.warning(f"Failed to get GPU memory info: {e}")
            return None

    def should_use_gpu(self, config: Dict[str, Any]) -> bool:
        """
        Determine if GPU should be used based on availability and config.

        DOCGEN:
        Purpose: Decide whether to use GPU based on hardware availability and user config
        Usage: Call before model operations to respect user preferences and hardware limits
        Context: Combines hardware detection with user configuration for final decision
        Dependencies: None (uses cached detection and provided config)
        Returns: True if GPU should be used, False to use CPU
        """
        gpu_config = config.get('gpu', {})
        gpu_enabled = gpu_config.get('enabled', True)
        return self._gpu_available and gpu_enabled

    def get_recommended_memory_fraction(self, config: Dict[str, Any]) -> float:
        """
        Get recommended GPU memory fraction based on config.

        DOCGEN:
        Purpose: Return configured GPU memory limit as fraction (0.0 to 1.0)
        Usage: Use to configure GPU memory limits for model operations
        Context: Prevents OOM errors by limiting GPU memory usage
        Dependencies: None (reads from provided config)
        Returns: Float between 0.0 and 1.0 representing max GPU memory fraction to use
        """
        gpu_config = config.get('gpu', {})
        memory_fraction = gpu_config.get('memory_fraction', 0.5)
        return max(0.0, min(1.0, memory_fraction))  # Clamp to [0, 1]


def get_gpu_detector() -> GPUDetector:
    """
    Get or create singleton GPU detector instance.

    DOCGEN:
    Purpose: Provide singleton access to GPU detector to avoid repeated detection
    Usage: Call to get shared GPUDetector instance throughout application
    Context: Implements singleton pattern for efficient GPU detection caching
    Dependencies: GPUDetector class
    Returns: Shared GPUDetector instance
    """
    global _gpu_detector_instance
    if '_gpu_detector_instance' not in globals():
        _gpu_detector_instance = GPUDetector()
    return _gpu_detector_instance
