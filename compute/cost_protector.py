"""
Cost Protection Engine for Oracle Cloud Auto Instance Creator.
Enforces strict Always Free resource guardrails.
"""

from typing import Tuple
from config.settings import InstanceSpec
from logger.log_manager import logger


class CostProtector:
    """Enforces strict Always Free validation rules to prevent billable resource creation."""

    @staticmethod
    def validate_instance_spec(spec: InstanceSpec) -> Tuple[bool, str]:
        """
        Validates instance specification against Always Free limits.
        Returns:
            Tuple[bool, str]: (is_valid, validation_message)
        """
        if not spec.always_free_mode:
            logger.warning("Always Free Mode is DISABLED. Paid resource creation may incur charges!")
            return True, "Always Free mode is disabled by user."

        if spec.shape != "VM.Standard.A1.Flex":
            msg = f"Shape '{spec.shape}' violates Always Free rules. Only 'VM.Standard.A1.Flex' is allowed."
            logger.error(msg)
            return False, msg

        if spec.ocpus > 2.0:
            msg = f"OCPU allocation ({spec.ocpus}) exceeds Always Free limit of 2.0 OCPU."
            logger.error(msg)
            return False, msg

        if spec.memory_in_gbs > 12.0:
            msg = f"Memory allocation ({spec.memory_in_gbs} GB) exceeds Always Free limit of 12.0 GB."
            logger.error(msg)
            return False, msg

        if spec.boot_volume_size_in_gbs > 50:
            msg = f"Boot volume size ({spec.boot_volume_size_in_gbs} GB) exceeds Always Free limit of 50 GB."
            logger.error(msg)
            return False, msg

        msg = "Specification fully complies with Oracle Cloud Always Free tier limits."
        logger.info(msg)
        return True, msg
