#!/usr/bin/env python3
"""
UFW Firewall Manager for Minecraft DDoS Protection
Advanced firewall rules management with rate limiting and IP blocking
"""

import subprocess
import json
import time
import logging
import threading
from typing import Dict, List, Set
import ipaddress

logger = logging.getLogger(__name__)

class UFWManager:
    """Advanced UFW Firewall Management"""
    
    def __init__(self, config_file: str = 'firewall_config.json'):
        self.config_file = config_file
        self.config = self.load_config()
        self.blocked_ips = set()
        self.rate_limits = {}
        self.connection_tracking = {}
        self.monitoring = False
        
    def load_config(self) -> Dict:
        """Load firewall configuration"""
        try:
            with open(self.config_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            default_config = {
                "default_policy": "deny",
                "allowed_ports": [22, 80, 443, 8080, 25565],
                "rate_limits": {
                    "max_connections_per_ip": 10,
                    "max_connections_per_minute": 100,
                    "block_duration_minutes": 60
                },
                "ddos_protection": {
                    "enabled": True,
                    "threshold_connections": 50,
                    "threshold_packets_per_second": 1000,
                    "auto_block": True
                },
                "whitelist": [],
                "blacklist": []
            }
            self.save_config(default_config)
            return default_config
    
    def save_config(self, config: Dict = None):
        """Save firewall configuration"""
        if config is None:
            config = self.config
        with open(self.config_file, 'w') as f:
            json.dump(config, f, indent=2)
    
    def reset_ufw(self):
        """Reset UFW to default state"""
        try:
            subprocess.run(['ufw', '--force', 'reset'], check=True)
            logger.info("UFW reset to default state")
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to reset UFW: {e}")
    
    def enable_ufw(self):
        """Enable UFW firewall"""
        try:
            # Set default policies
            subprocess.run(['ufw', 'default', 'deny', 'incoming'], check=True)
            subprocess.run(['ufw', 'default', 'allow', 'outgoing'], check=True)
            
            # Allow essential ports
            for port in self.config["allowed_ports"]:
                self.allow_port(port)
            
            # Enable UFW
            subprocess.run(['ufw', '--force', 'enable'], check=True)
            logger.info("UFW firewall enabled with default rules")
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to enable UFW: {e}")
    
    def allow_port(self, port: int, protocol: str = 'tcp', source: str = None):
        """Allow specific port through firewall"""
        try:
            if source:
                cmd = ['ufw', 'allow', f'{port}/{protocol}', 'from', source]
            else:
                cmd = ['ufw', 'allow', f'{port}/{protocol}']
            
            subprocess.run(cmd, check=True)
            logger.info(f"Allowed port {port}/{protocol}" + (f" from {source}" if source else ""))
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to allow port {port}: {e}")
    
    def deny_port(self, port: int, protocol: str = 'tcp', source: str = None):
        """Deny specific port through firewall"""
        try:
            if source:
                cmd = ['ufw', 'deny', f'{port}/{protocol}', 'from', source]
            else:
                cmd = ['ufw', 'deny', f'{port}/{protocol}']
            
            subprocess.run(cmd, check=True)
            logger.info(f"Denied port {port}/{protocol}" + (f" from {source}" if source else ""))
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to deny port {port}: {e}")
    
    def block_ip(self, ip: str, duration_minutes: int = None):
        """Block an IP address"""
        try:
            # Validate IP address
            ipaddress.ip_address(ip)
            
            # Add to blacklist
            if ip not in self.config["blacklist"]:
                self.config["blacklist"].append(ip)
                self.save_config()
            
            # Add UFW rule
            subprocess.run(['ufw', 'deny', 'from', ip], check=True)
            
            # Track blocked IP
            self.blocked_ips.add(ip)
            
            # Schedule unblock if duration specified
            if duration_minutes:
                threading.Timer(
                    duration_minutes * 60,
                    lambda: self.unblock_ip(ip)
                ).start()
            
            logger.info(f"Blocked IP: {ip}" + (f" for {duration_minutes} minutes" if duration_minutes else ""))
        except (subprocess.CalledProcessError, ValueError) as e:
            logger.error(f"Failed to block IP {ip}: {e}")
    
    def unblock_ip(self, ip: str):
        """Unblock an IP address"""
        try:
            # Remove from blacklist
            if ip in self.config["blacklist"]:
                self.config["blacklist"].remove(ip)
                self.save_config()
            
            # Remove UFW rule
            subprocess.run(['ufw', 'delete', 'deny', 'from', ip], check=True)
            
            # Remove from tracking
            self.blocked_ips.discard(ip)
            
            logger.info(f"Unblocked IP: {ip}")
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to unblock IP {ip}: {e}")
    
    def whitelist_ip(self, ip: str):
        """Add IP to whitelist"""
        try:
            # Validate IP address
            ipaddress.ip_address(ip)
            
            if ip not in self.config["whitelist"]:
                self.config["whitelist"].append(ip)
                self.save_config()
            
            # Allow all traffic from this IP
            subprocess.run(['ufw', 'allow', 'from', ip], check=True)
            
            logger.info(f"Whitelisted IP: {ip}")
        except (subprocess.CalledProcessError, ValueError) as e:
            logger.error(f"Failed to whitelist IP {ip}: {e}")
    
    def remove_whitelist_ip(self, ip: str):
        """Remove IP from whitelist"""
        try:
            if ip in self.config["whitelist"]:
                self.config["whitelist"].remove(ip)
                self.save_config()
            
            # Remove allow rule
            subprocess.run(['ufw', 'delete', 'allow', 'from', ip], check=True)
            
            logger.info(f"Removed IP from whitelist: {ip}")
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to remove IP from whitelist {ip}: {e}")
    
    def get_ufw_status(self) -> Dict:
        """Get UFW firewall status"""
        try:
            # Get UFW status
            result = subprocess.run(['ufw', 'status', 'verbose'], 
                                  capture_output=True, text=True, check=True)
            
            status = {
                "enabled": "Status: active" in result.stdout,
                "rules": result.stdout,
                "blocked_ips": list(self.blocked_ips),
                "whitelist": self.config["whitelist"],
                "blacklist": self.config["blacklist"]
            }
            
            return status
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to get UFW status: {e}")
            return {"enabled": False, "error": str(e)}
    
    def monitor_connections(self):
        """Monitor network connections for DDoS detection"""
        self.monitoring = True
        
        while self.monitoring:
            try:
                # Get current connections
                result = subprocess.run(['netstat', '-tn'], 
                                      capture_output=True, text=True, check=True)
                
                connections = {}
                for line in result.stdout.split('\n'):
                    if 'ESTABLISHED' in line:
                        parts = line.split()
                        if len(parts) >= 5:
                            local_addr = parts[3]
                            remote_addr = parts[4]
                            
                            # Extract IP from remote address
                            if ':' in remote_addr:
                                remote_ip = remote_addr.split(':')[0]
                                if remote_ip not in connections:
                                    connections[remote_ip] = 0
                                connections[remote_ip] += 1
                
                # Check for DDoS patterns
                for ip, count in connections.items():
                    if count > self.config["ddos_protection"]["threshold_connections"]:
                        if ip not in self.config["whitelist"]:
                            logger.warning(f"DDoS detected from {ip}: {count} connections")
                            if self.config["ddos_protection"]["auto_block"]:
                                self.block_ip(ip, 
                                            self.config["rate_limits"]["block_duration_minutes"])
                
                time.sleep(10)  # Check every 10 seconds
                
            except Exception as e:
                logger.error(f"Error monitoring connections: {e}")
                time.sleep(30)
    
    def start_monitoring(self):
        """Start connection monitoring in background thread"""
        monitor_thread = threading.Thread(target=self.monitor_connections, daemon=True)
        monitor_thread.start()
        logger.info("Started connection monitoring")
    
    def stop_monitoring(self):
        """Stop connection monitoring"""
        self.monitoring = False
        logger.info("Stopped connection monitoring")
    
    def create_minecraft_protection_rules(self, proxy_ports: List[int]):
        """Create specific protection rules for Minecraft servers"""
        try:
            # Allow Minecraft proxy ports
            for port in proxy_ports:
                self.allow_port(port, 'tcp')
            
            # Rate limiting rules (using iptables through UFW)
            for port in proxy_ports:
                # Limit connections per IP
                max_conn = self.config["rate_limits"]["max_connections_per_ip"]
                subprocess.run([
                    'iptables', '-A', 'INPUT', '-p', 'tcp', '--dport', str(port),
                    '-m', 'connlimit', '--connlimit-above', str(max_conn),
                    '-j', 'DROP'
                ], check=False)
                
                # Limit new connections per minute
                max_new = self.config["rate_limits"]["max_connections_per_minute"]
                subprocess.run([
                    'iptables', '-A', 'INPUT', '-p', 'tcp', '--dport', str(port),
                    '-m', 'state', '--state', 'NEW',
                    '-m', 'recent', '--set', '--name', f'minecraft_{port}'
                ], check=False)
                
                subprocess.run([
                    'iptables', '-A', 'INPUT', '-p', 'tcp', '--dport', str(port),
                    '-m', 'state', '--state', 'NEW',
                    '-m', 'recent', '--update', '--seconds', '60',
                    '--hitcount', str(max_new), '--name', f'minecraft_{port}',
                    '-j', 'DROP'
                ], check=False)
            
            logger.info(f"Created Minecraft protection rules for ports: {proxy_ports}")
            
        except Exception as e:
            logger.error(f"Failed to create Minecraft protection rules: {e}")
    
    def cleanup_old_rules(self):
        """Clean up old firewall rules"""
        try:
            # Remove old iptables rules
            subprocess.run(['iptables', '-F'], check=False)
            subprocess.run(['iptables', '-X'], check=False)
            
            # Reload UFW
            subprocess.run(['ufw', 'reload'], check=True)
            
            logger.info("Cleaned up old firewall rules")
        except Exception as e:
            logger.error(f"Failed to cleanup old rules: {e}")

class DDoSProtection:
    """Advanced DDoS Protection using multiple techniques"""
    
    def __init__(self, ufw_manager: UFWManager):
        self.ufw_manager = ufw_manager
        self.attack_patterns = {}
        self.protection_active = False
        
    def detect_syn_flood(self, threshold: int = 100):
        """Detect SYN flood attacks"""
        try:
            result = subprocess.run(['netstat', '-n'], 
                                  capture_output=True, text=True, check=True)
            
            syn_count = result.stdout.count('SYN_RECV')
            if syn_count > threshold:
                logger.warning(f"SYN flood detected: {syn_count} SYN_RECV connections")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to detect SYN flood: {e}")
            return False
    
    def detect_udp_flood(self, threshold: int = 1000):
        """Detect UDP flood attacks"""
        try:
            result = subprocess.run(['netstat', '-un'], 
                                  capture_output=True, text=True, check=True)
            
            udp_count = len([line for line in result.stdout.split('\n') 
                           if 'UDP' in line and 'ESTABLISHED' not in line])
            
            if udp_count > threshold:
                logger.warning(f"UDP flood detected: {udp_count} UDP connections")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to detect UDP flood: {e}")
            return False
    
    def enable_tcp_syn_cookies(self):
        """Enable TCP SYN cookies protection"""
        try:
            with open('/proc/sys/net/ipv4/tcp_syncookies', 'w') as f:
                f.write('1')
            logger.info("Enabled TCP SYN cookies")
        except Exception as e:
            logger.error(f"Failed to enable SYN cookies: {e}")
    
    def set_connection_limits(self):
        """Set system-wide connection limits"""
        try:
            # Increase connection tracking table size
            with open('/proc/sys/net/nf_conntrack_max', 'w') as f:
                f.write('65536')
            
            # Set connection timeout
            with open('/proc/sys/net/netfilter/nf_conntrack_tcp_timeout_established', 'w') as f:
                f.write('300')
            
            logger.info("Set connection limits")
        except Exception as e:
            logger.error(f"Failed to set connection limits: {e}")
    
    def start_protection(self):
        """Start DDoS protection"""
        self.protection_active = True
        
        # Enable system protections
        self.enable_tcp_syn_cookies()
        self.set_connection_limits()
        
        # Start monitoring thread
        monitor_thread = threading.Thread(target=self._monitor_attacks, daemon=True)
        monitor_thread.start()
        
        logger.info("DDoS protection started")
    
    def stop_protection(self):
        """Stop DDoS protection"""
        self.protection_active = False
        logger.info("DDoS protection stopped")
    
    def _monitor_attacks(self):
        """Monitor for various attack patterns"""
        while self.protection_active:
            try:
                # Check for SYN flood
                if self.detect_syn_flood():
                    logger.warning("SYN flood attack detected - activating protection")
                
                # Check for UDP flood
                if self.detect_udp_flood():
                    logger.warning("UDP flood attack detected - activating protection")
                
                time.sleep(5)  # Check every 5 seconds
                
            except Exception as e:
                logger.error(f"Error in attack monitoring: {e}")
                time.sleep(30)

if __name__ == "__main__":
    # Test the firewall manager
    ufw = UFWManager()
    ufw.enable_ufw()
    
    # Test DDoS protection
    ddos_protection = DDoSProtection(ufw)
    ddos_protection.start_protection()
    
    # Start monitoring
    ufw.start_monitoring()
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        ufw.stop_monitoring()
        ddos_protection.stop_protection()
        logger.info("Firewall manager stopped")
