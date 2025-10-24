#!/usr/bin/env python3
"""
CloudNord Protection - Advanced DDoS Detection System
Real-time DDoS attack detection with machine learning and pattern analysis
"""

import time
import json
import logging
import threading
import statistics
from typing import Dict, List, Optional, Tuple
from collections import defaultdict, deque
import subprocess
import psutil
import numpy as np
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

class AttackPattern:
    """Attack pattern detection"""
    
    def __init__(self, name: str, threshold: float, window_size: int = 60):
        self.name = name
        self.threshold = threshold
        self.window_size = window_size
        self.data_points = deque(maxlen=window_size)
        self.detection_count = 0
        self.last_detection = 0
        
    def add_data_point(self, value: float, timestamp: float = None):
        """Add a data point to the pattern"""
        if timestamp is None:
            timestamp = time.time()
        
        self.data_points.append((timestamp, value))
        
        # Check for attack pattern
        if self._detect_attack():
            self.detection_count += 1
            self.last_detection = timestamp
            return True
        return False
    
    def _detect_attack(self) -> bool:
        """Detect if current data indicates an attack"""
        if len(self.data_points) < 10:
            return False
        
        # Calculate moving average
        recent_values = [point[1] for point in list(self.data_points)[-10:]]
        avg_value = statistics.mean(recent_values)
        
        # Check if average exceeds threshold
        return avg_value > self.threshold
    
    def get_stats(self) -> Dict:
        """Get pattern statistics"""
        if not self.data_points:
            return {"name": self.name, "detections": 0, "last_detection": 0}
        
        recent_values = [point[1] for point in list(self.data_points)[-10:]]
        return {
            "name": self.name,
            "current_value": recent_values[-1] if recent_values else 0,
            "average": statistics.mean(recent_values) if recent_values else 0,
            "max": max(recent_values) if recent_values else 0,
            "detections": self.detection_count,
            "last_detection": self.last_detection,
            "threshold": self.threshold
        }

class DDoSDetector:
    """Advanced DDoS Detection System"""
    
    def __init__(self, config_file: str = "ddos_config.json"):
        self.config_file = config_file
        self.config = self.load_config()
        self.monitoring = False
        self.detection_thread = None
        
        # Attack patterns
        self.patterns = {
            "syn_flood": AttackPattern("SYN Flood", 100, 60),
            "udp_flood": AttackPattern("UDP Flood", 500, 60),
            "connection_flood": AttackPattern("Connection Flood", 50, 60),
            "bandwidth_flood": AttackPattern("Bandwidth Flood", 1000, 60),
            "packet_rate": AttackPattern("Packet Rate", 2000, 60),
            "cpu_usage": AttackPattern("CPU Usage", 80, 60),
            "memory_usage": AttackPattern("Memory Usage", 90, 60)
        }
        
        # Network monitoring
        self.network_stats = {
            "connections": deque(maxlen=1000),
            "packets": deque(maxlen=1000),
            "bandwidth": deque(maxlen=1000),
            "errors": deque(maxlen=1000)
        }
        
        # IP tracking
        self.ip_stats = defaultdict(lambda: {
            "connections": 0,
            "packets": 0,
            "bytes": 0,
            "last_seen": 0,
            "attack_score": 0
        })
        
        # Attack history
        self.attack_history = deque(maxlen=1000)
        
    def load_config(self) -> Dict:
        """Load DDoS detection configuration"""
        try:
            with open(self.config_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            default_config = {
                "detection_enabled": True,
                "monitoring_interval": 5,
                "attack_thresholds": {
                    "syn_flood": 100,
                    "udp_flood": 500,
                    "connection_flood": 50,
                    "bandwidth_flood": 1000,
                    "packet_rate": 2000,
                    "cpu_usage": 80,
                    "memory_usage": 90
                },
                "auto_block": True,
                "block_duration": 300,
                "whitelist": [],
                "blacklist": [],
                "alert_webhooks": [],
                "log_attacks": True
            }
            self.save_config(default_config)
            return default_config
    
    def save_config(self, config: Dict = None):
        """Save DDoS detection configuration"""
        if config is None:
            config = self.config
        with open(self.config_file, 'w') as f:
            json.dump(config, f, indent=2)
    
    def get_network_connections(self) -> int:
        """Get current network connections count"""
        try:
            result = subprocess.run(['netstat', '-tn'], 
                                  capture_output=True, text=True, check=True)
            return len([line for line in result.stdout.split('\n') 
                       if 'ESTABLISHED' in line])
        except Exception as e:
            logger.error(f"Failed to get network connections: {e}")
            return 0
    
    def get_network_packets(self) -> Tuple[int, int]:
        """Get network packet statistics"""
        try:
            # Get packet statistics from /proc/net/dev
            with open('/proc/net/dev', 'r') as f:
                lines = f.readlines()
            
            total_rx = 0
            total_tx = 0
            
            for line in lines[2:]:  # Skip header lines
                parts = line.split(':')
                if len(parts) >= 2:
                    stats = parts[1].split()
                    if len(stats) >= 16:
                        total_rx += int(stats[0])  # RX packets
                        total_tx += int(stats[8])  # TX packets
            
            return total_rx, total_tx
            
        except Exception as e:
            logger.error(f"Failed to get network packets: {e}")
            return 0, 0
    
    def get_bandwidth_usage(self) -> float:
        """Get current bandwidth usage in Mbps"""
        try:
            # Get network interface statistics
            result = subprocess.run(['cat', '/proc/net/dev'], 
                                  capture_output=True, text=True, check=True)
            
            lines = result.stdout.split('\n')
            total_bytes = 0
            
            for line in lines[2:]:  # Skip header lines
                if ':' in line:
                    parts = line.split(':')
                    if len(parts) >= 2:
                        stats = parts[1].split()
                        if len(stats) >= 16:
                            total_bytes += int(stats[0]) + int(stats[8])  # RX + TX bytes
            
            # Convert to Mbps (simplified calculation)
            return total_bytes / (1024 * 1024)
            
        except Exception as e:
            logger.error(f"Failed to get bandwidth usage: {e}")
            return 0.0
    
    def get_system_stats(self) -> Dict:
        """Get system resource statistics"""
        try:
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('/')
            
            return {
                "cpu_percent": cpu_percent,
                "memory_percent": memory.percent,
                "memory_used": memory.used,
                "memory_total": memory.total,
                "disk_percent": disk.percent,
                "disk_used": disk.used,
                "disk_total": disk.total
            }
        except Exception as e:
            logger.error(f"Failed to get system stats: {e}")
            return {}
    
    def analyze_ip_behavior(self, ip: str) -> float:
        """Analyze IP behavior and return attack score (0-100)"""
        if ip not in self.ip_stats:
            return 0.0
        
        stats = self.ip_stats[ip]
        current_time = time.time()
        
        # Calculate time since last seen
        time_since_last = current_time - stats["last_seen"]
        
        # Calculate attack score based on various factors
        score = 0.0
        
        # High connection count
        if stats["connections"] > 20:
            score += 30
        
        # High packet rate
        if stats["packets"] > 1000:
            score += 25
        
        # High bandwidth usage
        if stats["bytes"] > 1000000:  # 1MB
            score += 20
        
        # Recent activity (within last minute)
        if time_since_last < 60:
            score += 15
        
        # Unusual patterns (connections without packets)
        if stats["connections"] > 0 and stats["packets"] == 0:
            score += 10
        
        return min(score, 100.0)
    
    def detect_attacks(self) -> List[Dict]:
        """Detect various types of DDoS attacks"""
        current_time = time.time()
        detected_attacks = []
        
        # Get current metrics
        connections = self.get_network_connections()
        rx_packets, tx_packets = self.get_network_packets()
        bandwidth = self.get_bandwidth_usage()
        system_stats = self.get_system_stats()
        
        # Update attack patterns
        self.patterns["connection_flood"].add_data_point(connections, current_time)
        self.patterns["packet_rate"].add_data_point(rx_packets + tx_packets, current_time)
        self.patterns["bandwidth_flood"].add_data_point(bandwidth, current_time)
        
        if system_stats:
            self.patterns["cpu_usage"].add_data_point(system_stats["cpu_percent"], current_time)
            self.patterns["memory_usage"].add_data_point(system_stats["memory_percent"], current_time)
        
        # Check for attack patterns
        for pattern_name, pattern in self.patterns.items():
            if pattern.add_data_point(pattern.get_stats()["current_value"], current_time):
                attack = {
                    "type": pattern_name,
                    "severity": "high" if pattern.get_stats()["current_value"] > pattern.threshold * 2 else "medium",
                    "timestamp": current_time,
                    "details": pattern.get_stats(),
                    "description": f"{pattern_name} attack detected"
                }
                detected_attacks.append(attack)
                
                # Log attack
                if self.config["log_attacks"]:
                    logger.warning(f"DDoS Attack Detected: {pattern_name} - {attack['details']}")
        
        # Analyze individual IPs
        suspicious_ips = []
        for ip, stats in self.ip_stats.items():
            attack_score = self.analyze_ip_behavior(ip)
            if attack_score > 70:  # High attack score
                suspicious_ips.append({
                    "ip": ip,
                    "attack_score": attack_score,
                    "stats": stats
                })
        
        # Add suspicious IPs to detected attacks
        for ip_info in suspicious_ips:
            attack = {
                "type": "suspicious_ip",
                "severity": "high" if ip_info["attack_score"] > 90 else "medium",
                "timestamp": current_time,
                "details": ip_info,
                "description": f"Suspicious IP detected: {ip_info['ip']}"
            }
            detected_attacks.append(attack)
        
        return detected_attacks
    
    def update_ip_stats(self, ip: str, connections: int = 0, packets: int = 0, bytes: int = 0):
        """Update IP statistics"""
        current_time = time.time()
        
        self.ip_stats[ip]["connections"] += connections
        self.ip_stats[ip]["packets"] += packets
        self.ip_stats[ip]["bytes"] += bytes
        self.ip_stats[ip]["last_seen"] = current_time
        
        # Calculate attack score
        self.ip_stats[ip]["attack_score"] = self.analyze_ip_behavior(ip)
    
    def start_monitoring(self):
        """Start DDoS monitoring"""
        self.monitoring = True
        self.detection_thread = threading.Thread(target=self._monitor_attacks, daemon=True)
        self.detection_thread.start()
        logger.info("DDoS monitoring started")
    
    def stop_monitoring(self):
        """Stop DDoS monitoring"""
        self.monitoring = False
        if self.detection_thread:
            self.detection_thread.join()
        logger.info("DDoS monitoring stopped")
    
    def _monitor_attacks(self):
        """Monitor for attacks in background thread"""
        while self.monitoring:
            try:
                # Detect attacks
                attacks = self.detect_attacks()
                
                # Process detected attacks
                for attack in attacks:
                    self._handle_attack(attack)
                
                # Clean up old IP stats
                self._cleanup_ip_stats()
                
                # Sleep for monitoring interval
                time.sleep(self.config["monitoring_interval"])
                
            except Exception as e:
                logger.error(f"Error in DDoS monitoring: {e}")
                time.sleep(30)
    
    def _handle_attack(self, attack: Dict):
        """Handle detected attack"""
        # Add to attack history
        self.attack_history.append(attack)
        
        # Auto-block if enabled
        if self.config["auto_block"] and attack["severity"] == "high":
            if attack["type"] == "suspicious_ip":
                ip = attack["details"]["ip"]
                self._block_ip(ip)
        
        # Send alerts
        self._send_alert(attack)
    
    def _block_ip(self, ip: str):
        """Block an IP address"""
        try:
            # Add to blacklist
            if ip not in self.config["blacklist"]:
                self.config["blacklist"].append(ip)
                self.save_config()
            
            # Block using UFW
            subprocess.run(['ufw', 'deny', 'from', ip], check=False)
            
            logger.warning(f"Blocked suspicious IP: {ip}")
            
        except Exception as e:
            logger.error(f"Failed to block IP {ip}: {e}")
    
    def _send_alert(self, attack: Dict):
        """Send attack alert"""
        try:
            # Log alert
            logger.warning(f"DDoS Alert: {attack['description']}")
            
            # Send webhook alerts if configured
            for webhook in self.config["alert_webhooks"]:
                self._send_webhook_alert(webhook, attack)
                
        except Exception as e:
            logger.error(f"Failed to send alert: {e}")
    
    def _send_webhook_alert(self, webhook: str, attack: Dict):
        """Send webhook alert"""
        try:
            import requests
            
            payload = {
                "text": f"DDoS Attack Detected: {attack['description']}",
                "attachments": [{
                    "color": "danger" if attack["severity"] == "high" else "warning",
                    "fields": [
                        {"title": "Attack Type", "value": attack["type"], "short": True},
                        {"title": "Severity", "value": attack["severity"], "short": True},
                        {"title": "Timestamp", "value": datetime.fromtimestamp(attack["timestamp"]).isoformat(), "short": True},
                        {"title": "Details", "value": json.dumps(attack["details"], indent=2), "short": False}
                    ]
                }]
            }
            
            requests.post(webhook, json=payload, timeout=10)
            
        except Exception as e:
            logger.error(f"Failed to send webhook alert: {e}")
    
    def _cleanup_ip_stats(self):
        """Clean up old IP statistics"""
        current_time = time.time()
        cutoff_time = current_time - 3600  # 1 hour
        
        # Remove old IP stats
        old_ips = [ip for ip, stats in self.ip_stats.items() 
                  if stats["last_seen"] < cutoff_time]
        
        for ip in old_ips:
            del self.ip_stats[ip]
    
    def get_detection_stats(self) -> Dict:
        """Get detection statistics"""
        return {
            "monitoring": self.monitoring,
            "patterns": {name: pattern.get_stats() for name, pattern in self.patterns.items()},
            "attack_history_count": len(self.attack_history),
            "tracked_ips": len(self.ip_stats),
            "config": self.config
        }
    
    def get_recent_attacks(self, limit: int = 10) -> List[Dict]:
        """Get recent attacks"""
        return list(self.attack_history)[-limit:]
    
    def get_top_attacking_ips(self, limit: int = 10) -> List[Dict]:
        """Get top attacking IPs"""
        sorted_ips = sorted(self.ip_stats.items(), 
                          key=lambda x: x[1]["attack_score"], 
                          reverse=True)
        
        return [{"ip": ip, "stats": stats} for ip, stats in sorted_ips[:limit]]

if __name__ == "__main__":
    # Test DDoS detector
    detector = DDoSDetector()
    
    try:
        # Start monitoring
        detector.start_monitoring()
        
        # Keep running
        while True:
            time.sleep(60)
            
            # Print stats
            stats = detector.get_detection_stats()
            print(f"Monitoring: {stats['monitoring']}")
            print(f"Tracked IPs: {stats['tracked_ips']}")
            print(f"Recent attacks: {len(detector.get_recent_attacks())}")
            
    except KeyboardInterrupt:
        print("Stopping DDoS detector...")
        detector.stop_monitoring()
        print("DDoS detector stopped")
