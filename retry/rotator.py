"""
Availability Domain & Fault Domain Rotator Module.
Manages round-robin rotation state across ADs and FDs.
"""

from typing import List, Tuple, Optional
from logger.log_manager import logger


class DomainRotator:
    """Manages round-robin selection and rotation for ADs and FDs."""

    def __init__(
        self,
        availability_domains: List[str],
        rotate_ad: bool = True,
        rotate_fd: bool = True
    ):
        self.availability_domains = availability_domains if availability_domains else ["AD-1"]
        self.rotate_ad = rotate_ad
        self.rotate_fd = rotate_fd
        self.ad_index = 0
        self.fd_index = 0
        self.fault_domains_preset = ["FAULT-DOMAIN-1", "FAULT-DOMAIN-2", "FAULT-DOMAIN-3"]

    def get_next_domain_pair(self) -> Tuple[str, str]:
        """
        Returns (current_ad, current_fd) and advances rotation pointers for next attempt.
        """
        current_ad = self.availability_domains[self.ad_index]
        current_fd = self.fault_domains_preset[self.fd_index]

        logger.info(f"Domain Rotator Selected: AD='{current_ad}', FD='{current_fd}'")

        # Advance FD pointer
        if self.rotate_fd:
            self.fd_index = (self.fd_index + 1) % len(self.fault_domains_preset)
            # If FD wrapped back to 0, advance AD pointer
            if self.fd_index == 0 and self.rotate_ad:
                self.ad_index = (self.ad_index + 1) % len(self.availability_domains)
        elif self.rotate_ad:
            self.ad_index = (self.ad_index + 1) % len(self.availability_domains)

        return current_ad, current_fd
