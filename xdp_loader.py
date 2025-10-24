#!/usr/bin/env python3
"""
CloudNord Protection - XDP Loader and Management System
Advanced eBPF XDP program loader with real-time management capabilities
"""

import os
import sys
import time
import json
import logging
import subprocess
import threading
from typing import Dict, List, Optional, Tuple
import ctypes
from ctypes import Structure, c_uint32, c_uint8, c_uint16, POINTER
import struct

logger = logging.getLogger(__name__)

class ConnectionInfo(Structure):
    """Connection tracking structure matching eBPF program"""
    _fields_ = [
        ("last_seen", c_uint32),
        ("packet_count", c_uint32),
        ("connection_count", c_uint32),
        ("syn_count", c_uint32),
        ("is_blocked", c_uint8),
        ("is_whitelisted", c_uint8),
        ("attack_type", c_uint8),
        ("reserved", c_uint8)
    ]

class AttackStats(Structure):
    """Attack statistics structure matching eBPF program"""
    _fields_ = [
        ("total_packets", c_uint32),
        ("dropped_packets", c_uint32),
        ("blocked_ips", c_uint32),
        ("syn_floods_detected", c_uint32),
        ("udp_floods_detected", c_uint32),
        ("connection_floods_detected", c_uint32)
    ]

class XDPLoader:
    """Advanced XDP Loader and Management System"""
    
    def __init__(self, interface: str = "eth0", config_file: str = "xdp_config.json"):
        self.interface = interface
        self.config_file = config_file
        self.config = self.load_config()
        self.xdp_program_path = None
        self.xdp_program_fd = None
        self.maps_fd = {}
        self.monitoring = False
        self.stats_thread = None
        
        # XDP program paths
        self.xdp_c_file = "xdp_minecraft_protection.c"
        self.xdp_o_file = "xdp_minecraft_protection.o"
        self.xdp_so_file = "xdp_minecraft_protection.so"
        
    def load_config(self) -> Dict:
        """Load XDP configuration"""
        try:
            with open(self.config_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            default_config = {
                "interface": "eth0",
                "max_connections_per_ip": 10,
                "max_packets_per_second": 1000,
                "max_syn_rate": 50,
                "block_duration_seconds": 300,
                "whitelist_size": 1000,
                "blacklist_size": 10000,
                "minecraft_ports": [25565, 25566, 25567, 25568, 25569, 25570],
                "protection_enabled": True,
                "auto_block": True,
                "whitelist": [],
                "blacklist": []
            }
            self.save_config(default_config)
            return default_config
    
    def save_config(self, config: Dict = None):
        """Save XDP configuration"""
        if config is None:
            config = self.config
        with open(self.config_file, 'w') as f:
            json.dump(config, f, indent=2)
    
    def check_dependencies(self) -> bool:
        """Check if all required dependencies are installed"""
        dependencies = [
            "clang",
            "llc",
            "ip",
            "tc",
            "bpftool"
        ]
        
        missing = []
        for dep in dependencies:
            try:
                subprocess.run([dep, "--version"], 
                             capture_output=True, check=True)
            except (subprocess.CalledProcessError, FileNotFoundError):
                missing.append(dep)
        
        if missing:
            logger.error(f"Missing dependencies: {', '.join(missing)}")
            logger.error("Please install: apt-get install clang llvm iproute2 bpftool")
            return False
        
        return True
    
    def compile_xdp_program(self) -> bool:
        """Compile the XDP eBPF program"""
        logger.info("Compiling XDP eBPF program...")
        
        try:
            # Compile C to eBPF bytecode
            compile_cmd = [
                "clang", "-O2", "-target", "bpf", "-c", 
                self.xdp_c_file, "-o", self.xdp_o_file
            ]
            
            result = subprocess.run(compile_cmd, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error(f"Failed to compile XDP program: {result.stderr}")
                return False
            
            logger.info("XDP program compiled successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to compile XDP program: {e}")
            return False
    
    def load_xdp_program(self) -> bool:
        """Load XDP program onto network interface"""
        logger.info(f"Loading XDP program on interface {self.interface}...")
        
        try:
            # Load XDP program using ip command
            load_cmd = [
                "ip", "link", "set", "dev", self.interface, 
                "xdp", "obj", self.xdp_o_file, "sec", "xdp"
            ]
            
            result = subprocess.run(load_cmd, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error(f"Failed to load XDP program: {result.stderr}")
                return False
            
            logger.info("XDP program loaded successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to load XDP program: {e}")
            return False
    
    def unload_xdp_program(self) -> bool:
        """Unload XDP program from network interface"""
        logger.info(f"Unloading XDP program from interface {self.interface}...")
        
        try:
            unload_cmd = [
                "ip", "link", "set", "dev", self.interface, "xdp", "off"
            ]
            
            result = subprocess.run(unload_cmd, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error(f"Failed to unload XDP program: {result.stderr}")
                return False
            
            logger.info("XDP program unloaded successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to unload XDP program: {e}")
            return False
    
    def get_xdp_stats(self) -> Dict:
        """Get XDP program statistics"""
        try:
            # Get XDP statistics using bpftool
            stats_cmd = ["bpftool", "prog", "show"]
            result = subprocess.run(stats_cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                logger.error(f"Failed to get XDP stats: {result.stderr}")
                return {}
            
            # Parse statistics
            stats = {}
            lines = result.stdout.split('\n')
            for line in lines:
                if 'xdp_minecraft_protection' in line:
                    parts = line.split()
                    if len(parts) >= 2:
                        stats['program_id'] = parts[0]
                        stats['program_type'] = parts[1]
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get XDP stats: {e}")
            return {}
    
    def get_map_stats(self) -> Dict:
        """Get BPF map statistics"""
        try:
            stats_cmd = ["bpftool", "map", "show"]
            result = subprocess.run(stats_cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                logger.error(f"Failed to get map stats: {result.stderr}")
                return {}
            
            # Parse map statistics
            maps = {}
            lines = result.stdout.split('\n')
            for line in lines:
                if 'connection_tracker' in line or 'whitelist' in line or 'blacklist' in line:
                    parts = line.split()
                    if len(parts) >= 2:
                        map_name = parts[1] if len(parts) > 1 else "unknown"
                        maps[map_name] = {
                            'id': parts[0],
                            'type': parts[1] if len(parts) > 1 else "unknown"
                        }
            
            return maps
            
        except Exception as e:
            logger.error(f"Failed to get map stats: {e}")
            return {}
    
    def add_to_whitelist(self, ip: str) -> bool:
        """Add IP to whitelist"""
        try:
            # Convert IP to integer
            ip_int = self.ip_to_int(ip)
            
            # Add to configuration
            if ip not in self.config["whitelist"]:
                self.config["whitelist"].append(ip)
                self.save_config()
            
            # Update BPF map (this would require more complex integration)
            logger.info(f"Added {ip} to whitelist")
            return True
            
        except Exception as e:
            logger.error(f"Failed to add IP to whitelist: {e}")
            return False
    
    def remove_from_whitelist(self, ip: str) -> bool:
        """Remove IP from whitelist"""
        try:
            if ip in self.config["whitelist"]:
                self.config["whitelist"].remove(ip)
                self.save_config()
            
            logger.info(f"Removed {ip} from whitelist")
            return True
            
        except Exception as e:
            logger.error(f"Failed to remove IP from whitelist: {e}")
            return False
    
    def add_to_blacklist(self, ip: str) -> bool:
        """Add IP to blacklist"""
        try:
            # Convert IP to integer
            ip_int = self.ip_to_int(ip)
            
            # Add to configuration
            if ip not in self.config["blacklist"]:
                self.config["blacklist"].append(ip)
                self.save_config()
            
            # Update BPF map (this would require more complex integration)
            logger.info(f"Added {ip} to blacklist")
            return True
            
        except Exception as e:
            logger.error(f"Failed to add IP to blacklist: {e}")
            return False
    
    def remove_from_blacklist(self, ip: str) -> bool:
        """Remove IP from blacklist"""
        try:
            if ip in self.config["blacklist"]:
                self.config["blacklist"].remove(ip)
                self.save_config()
            
            logger.info(f"Removed {ip} from blacklist")
            return True
            
        except Exception as e:
            logger.error(f"Failed to remove IP from blacklist: {e}")
            return False
    
    def ip_to_int(self, ip: str) -> int:
        """Convert IP address string to integer"""
        parts = ip.split('.')
        return (int(parts[0]) << 24) + (int(parts[1]) << 16) + (int(parts[2]) << 8) + int(parts[3])
    
    def int_to_ip(self, ip_int: int) -> str:
        """Convert integer to IP address string"""
        return f"{ip_int >> 24}.{(ip_int >> 16) & 0xFF}.{(ip_int >> 8) & 0xFF}.{ip_int & 0xFF}"
    
    def start_monitoring(self):
        """Start XDP monitoring thread"""
        self.monitoring = True
        self.stats_thread = threading.Thread(target=self._monitor_stats, daemon=True)
        self.stats_thread.start()
        logger.info("XDP monitoring started")
    
    def stop_monitoring(self):
        """Stop XDP monitoring"""
        self.monitoring = False
        if self.stats_thread:
            self.stats_thread.join()
        logger.info("XDP monitoring stopped")
    
    def _monitor_stats(self):
        """Monitor XDP statistics in background"""
        while self.monitoring:
            try:
                # Get and log statistics
                xdp_stats = self.get_xdp_stats()
                map_stats = self.get_map_stats()
                
                if xdp_stats:
                    logger.debug(f"XDP Stats: {xdp_stats}")
                
                if map_stats:
                    logger.debug(f"Map Stats: {map_stats}")
                
                time.sleep(10)  # Check every 10 seconds
                
            except Exception as e:
                logger.error(f"Error in XDP monitoring: {e}")
                time.sleep(30)
    
    def get_protection_status(self) -> Dict:
        """Get comprehensive protection status"""
        return {
            "xdp_loaded": self.is_xdp_loaded(),
            "interface": self.interface,
            "config": self.config,
            "xdp_stats": self.get_xdp_stats(),
            "map_stats": self.get_map_stats(),
            "whitelist": self.config["whitelist"],
            "blacklist": self.config["blacklist"]
        }
    
    def is_xdp_loaded(self) -> bool:
        """Check if XDP program is loaded"""
        try:
            check_cmd = ["ip", "link", "show", self.interface]
            result = subprocess.run(check_cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                return False
            
            return "xdp" in result.stdout.lower()
            
        except Exception as e:
            logger.error(f"Failed to check XDP status: {e}")
            return False
    
    def reload_program(self) -> bool:
        """Reload XDP program with new configuration"""
        logger.info("Reloading XDP program...")
        
        # Unload current program
        if not self.unload_xdp_program():
            return False
        
        # Wait a moment
        time.sleep(1)
        
        # Recompile and load
        if not self.compile_xdp_program():
            return False
        
        if not self.load_xdp_program():
            return False
        
        logger.info("XDP program reloaded successfully")
        return True
    
    def setup_xdp_protection(self) -> bool:
        """Complete XDP protection setup"""
        logger.info("Setting up XDP protection...")
        
        # Check dependencies
        if not self.check_dependencies():
            return False
        
        # Compile XDP program
        if not self.compile_xdp_program():
            return False
        
        # Load XDP program
        if not self.load_xdp_program():
            return False
        
        # Start monitoring
        self.start_monitoring()
        
        logger.info("XDP protection setup completed successfully")
        return True
    
    def cleanup_xdp_protection(self) -> bool:
        """Cleanup XDP protection"""
        logger.info("Cleaning up XDP protection...")
        
        # Stop monitoring
        self.stop_monitoring()
        
        # Unload XDP program
        if not self.unload_xdp_program():
            return False
        
        # Clean up compiled files
        try:
            if os.path.exists(self.xdp_o_file):
                os.remove(self.xdp_o_file)
            if os.path.exists(self.xdp_so_file):
                os.remove(self.xdp_so_file)
        except Exception as e:
            logger.warning(f"Failed to clean up compiled files: {e}")
        
        logger.info("XDP protection cleanup completed")
        return True

class XDPManager:
    """High-level XDP Management Interface"""
    
    def __init__(self, interface: str = "eth0"):
        self.loader = XDPLoader(interface)
        self.protection_active = False
    
    def start_protection(self) -> bool:
        """Start XDP protection"""
        if self.protection_active:
            logger.warning("XDP protection is already active")
            return True
        
        if self.loader.setup_xdp_protection():
            self.protection_active = True
            logger.info("XDP protection started successfully")
            return True
        else:
            logger.error("Failed to start XDP protection")
            return False
    
    def stop_protection(self) -> bool:
        """Stop XDP protection"""
        if not self.protection_active:
            logger.warning("XDP protection is not active")
            return True
        
        if self.loader.cleanup_xdp_protection():
            self.protection_active = False
            logger.info("XDP protection stopped successfully")
            return True
        else:
            logger.error("Failed to stop XDP protection")
            return False
    
    def get_status(self) -> Dict:
        """Get protection status"""
        return {
            "active": self.protection_active,
            "status": self.loader.get_protection_status()
        }
    
    def block_ip(self, ip: str) -> bool:
        """Block an IP address"""
        return self.loader.add_to_blacklist(ip)
    
    def unblock_ip(self, ip: str) -> bool:
        """Unblock an IP address"""
        return self.loader.remove_from_blacklist(ip)
    
    def whitelist_ip(self, ip: str) -> bool:
        """Whitelist an IP address"""
        return self.loader.add_to_whitelist(ip)
    
    def remove_whitelist_ip(self, ip: str) -> bool:
        """Remove IP from whitelist"""
        return self.loader.remove_from_whitelist(ip)

if __name__ == "__main__":
    # Test XDP loader
    xdp_manager = XDPManager("eth0")
    
    try:
        # Start protection
        if xdp_manager.start_protection():
            print("XDP protection started successfully")
            
            # Show status
            status = xdp_manager.get_status()
            print(f"Protection Status: {status}")
            
            # Keep running
            while True:
                time.sleep(60)
                
        else:
            print("Failed to start XDP protection")
            
    except KeyboardInterrupt:
        print("Stopping XDP protection...")
        xdp_manager.stop_protection()
        print("XDP protection stopped")
