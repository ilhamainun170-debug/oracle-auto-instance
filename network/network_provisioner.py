"""
Network Resource Provisioner Module (IPv4 Only).
Automatically provisions VCN, Internet Gateway, Route Table, Security List, and Public Subnet.
"""

from typing import Tuple
import oci
from auth.oci_auth import OCIAuthManager
from config.settings import NetworkConfig
from network.network_detector import NetworkDetector
from logger.log_manager import logger


class NetworkProvisioner:
    """Auto-provisions missing IPv4 networking resources in OCI."""

    def __init__(self, auth_manager: OCIAuthManager, compartment_ocid: str, net_config: NetworkConfig):
        self.auth_manager = auth_manager
        self.compartment_ocid = compartment_ocid
        self.net_config = net_config
        self.net_client = auth_manager.get_network_client()
        self.detector = NetworkDetector(auth_manager, compartment_ocid)

    def get_or_create_network(self) -> str:
        """
        Ensures a public subnet with IPv4 internet access is available.
        Returns the Subnet OCID ready for Compute instance launching.
        """
        # 1. Check if VCN exists
        vcn = self.detector.find_vcn_by_name(self.net_config.vcn_name)
        if not vcn:
            logger.info(f"VCN '{self.net_config.vcn_name}' not found. Creating new IPv4 VCN (10.0.0.0/16)...")
            vcn = self._create_vcn()
        else:
            logger.info(f"Using existing VCN OCID: {vcn.id}")

        # 2. Check if Public Subnet exists in this VCN
        subnet = self.detector.find_public_subnet(vcn.id, self.net_config.subnet_name)
        if not subnet:
            logger.info(f"Public Subnet '{self.net_config.subnet_name}' not found. Auto-provisioning network stack...")
            
            # Create Internet Gateway
            igw = self._create_internet_gateway(vcn.id)
            
            # Create Route Table with route 0.0.0.0/0 -> IGW
            route_table = self._create_route_table(vcn.id, igw.id)
            
            # Create Security List (SSH, HTTP, HTTPS, ICMP)
            sec_list = self._create_security_list(vcn.id)
            
            # Create Public Subnet (10.0.1.0/24)
            subnet = self._create_public_subnet(vcn.id, route_table.id, sec_list.id)

        logger.info(f"Public Subnet ready for instance launch: {subnet.id}")
        return subnet.id

    def _create_vcn(self) -> oci.core.models.Vcn:
        request = oci.core.models.CreateVcnDetails(
            compartment_id=self.compartment_ocid,
            cidr_block="10.0.0.0/16",
            display_name=self.net_config.vcn_name,
            dns_label="autovcn",
            is_ipv6_enabled=False  # Strictly IPv4-only
        )
        response = self.net_client.create_vcn(request)
        vcn = response.data
        
        # Wait until available
        oci.wait_until(self.net_client, self.net_client.get_vcn(vcn.id), 'lifecycle_state', 'AVAILABLE')
        logger.info(f"VCN '{vcn.display_name}' created successfully.")
        return vcn

    def _create_internet_gateway(self, vcn_id: str) -> oci.core.models.InternetGateway:
        request = oci.core.models.CreateInternetGatewayDetails(
            compartment_id=self.compartment_ocid,
            vcn_id=vcn_id,
            display_name="Auto-IGW-IPv4",
            is_enabled=True
        )
        response = self.net_client.create_internet_gateway(request)
        igw = response.data
        oci.wait_until(self.net_client, self.net_client.get_internet_gateway(igw.id), 'lifecycle_state', 'AVAILABLE')
        logger.info(f"Internet Gateway '{igw.display_name}' created.")
        return igw

    def _create_route_table(self, vcn_id: str, igw_id: str) -> oci.core.models.RouteTable:
        route_rule = oci.core.models.RouteRule(
            destination="0.0.0.0/0",
            destination_type="CIDR_BLOCK",
            network_entity_id=igw_id,
            description="Default route to Internet Gateway"
        )
        request = oci.core.models.CreateRouteTableDetails(
            compartment_id=self.compartment_ocid,
            vcn_id=vcn_id,
            display_name="Auto-RouteTable-IPv4",
            route_rules=[route_rule]
        )
        response = self.net_client.create_route_table(request)
        rt = response.data
        oci.wait_until(self.net_client, self.net_client.get_route_table(rt.id), 'lifecycle_state', 'AVAILABLE')
        logger.info(f"Route Table '{rt.display_name}' created.")
        return rt

    def _create_security_list(self, vcn_id: str) -> oci.core.models.SecurityList:
        ssh_rule = oci.core.models.IngressSecurityRule(
            protocol="6",  # TCP
            source="0.0.0.0/0",
            tcp_options=oci.core.models.TcpOptions(destination_port_range=oci.core.models.PortRange(min=22, max=22)),
            description="Allow SSH access"
        )
        http_rule = oci.core.models.IngressSecurityRule(
            protocol="6",
            source="0.0.0.0/0",
            tcp_options=oci.core.models.TcpOptions(destination_port_range=oci.core.models.PortRange(min=80, max=80)),
            description="Allow HTTP access"
        )
        https_rule = oci.core.models.IngressSecurityRule(
            protocol="6",
            source="0.0.0.0/0",
            tcp_options=oci.core.models.TcpOptions(destination_port_range=oci.core.models.PortRange(min=443, max=443)),
            description="Allow HTTPS access"
        )
        icmp_rule = oci.core.models.IngressSecurityRule(
            protocol="1",  # ICMP
            source="0.0.0.0/0",
            description="Allow ICMP traffic"
        )
        
        egress_rule = oci.core.models.EgressSecurityRule(
            protocol="all",
            destination="0.0.0.0/0",
            description="Allow all outbound traffic"
        )

        request = oci.core.models.CreateSecurityListDetails(
            compartment_id=self.compartment_ocid,
            vcn_id=vcn_id,
            display_name="Auto-SecurityList-IPv4",
            ingress_security_rules=[ssh_rule, http_rule, https_rule, icmp_rule],
            egress_security_rules=[egress_rule]
        )
        response = self.net_client.create_security_list(request)
        sec_list = response.data
        oci.wait_until(self.net_client, self.net_client.get_security_list(sec_list.id), 'lifecycle_state', 'AVAILABLE')
        logger.info(f"Security List '{sec_list.display_name}' created.")
        return sec_list

    def _create_public_subnet(self, vcn_id: str, route_table_id: str, sec_list_id: str) -> oci.core.models.Subnet:
        request = oci.core.models.CreateSubnetDetails(
            compartment_id=self.compartment_ocid,
            vcn_id=vcn_id,
            cidr_block="10.0.1.0/24",
            display_name=self.net_config.subnet_name,
            dns_label="autosubnet",
            route_table_id=route_table_id,
            security_list_ids=[sec_list_id],
            prohibit_public_ip_on_vnic=False  # Enable public IPv4 assignment
        )
        response = self.net_client.create_subnet(request)
        subnet = response.data
        oci.wait_until(self.net_client, self.net_client.get_subnet(subnet.id), 'lifecycle_state', 'AVAILABLE')
        logger.info(f"Public Subnet '{subnet.display_name}' created.")
        return subnet
