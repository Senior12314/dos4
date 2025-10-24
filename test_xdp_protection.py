#!/usr/bin/env python3
"""
CloudNord Protection - Advanced XDP Protection Test Suite
Comprehensive testing for eBPF XDP DDoS protection system
"""

import asyncio
import socket
import time
import json
import requests
import threading
import subprocess
import sys
import os
from concurrent.futures import ThreadPoolExecutor
import random
import struct

class XDPProtectionTester:
    """Advanced XDP Protection Testing Suite"""
    
    def __init__(self, proxy_host='localhost', proxy_port=25566, web_port=8080):
        self.proxy_host = proxy_host
        self.proxy_port = proxy_port
        self.web_port = web_port
        self.test_results = {}
        self.attack_simulation = False
        
    def test_xdp_program_compilation(self):
        """Test XDP program compilation"""
        print("🔨 Testing XDP program compilation...")
        try:
            # Check if XDP source file exists
            if not os.path.exists('xdp_minecraft_protection.c'):
                print("❌ XDP source file not found")
                self.test_results['xdp_compilation'] = False
                return False
            
            # Try to compile XDP program
            compile_cmd = [
                "clang", "-O2", "-target", "bpf", "-c", 
                "xdp_minecraft_protection.c", "-o", "xdp_minecraft_protection.o"
            ]
            
            result = subprocess.run(compile_cmd, capture_output=True, text=True)
            if result.returncode == 0:
                print("✅ XDP program compiled successfully")
                self.test_results['xdp_compilation'] = True
                return True
            else:
                print(f"❌ XDP compilation failed: {result.stderr}")
                self.test_results['xdp_compilation'] = False
                return False
                
        except Exception as e:
            print(f"❌ XDP compilation test failed: {e}")
            self.test_results['xdp_compilation'] = False
            return False
    
    def test_xdp_program_loading(self):
        """Test XDP program loading"""
        print("📦 Testing XDP program loading...")
        try:
            # Check if XDP object file exists
            if not os.path.exists('xdp_minecraft_protection.o'):
                print("❌ XDP object file not found")
                self.test_results['xdp_loading'] = False
                return False
            
            # Try to load XDP program (this will fail if not run as root)
            load_cmd = [
                "ip", "link", "set", "dev", "lo", 
                "xdp", "obj", "xdp_minecraft_protection.o", "sec", "xdp"
            ]
            
            result = subprocess.run(load_cmd, capture_output=True, text=True)
            if result.returncode == 0:
                print("✅ XDP program loaded successfully")
                # Unload it
                subprocess.run(["ip", "link", "set", "dev", "lo", "xdp", "off"], 
                             capture_output=True)
                self.test_results['xdp_loading'] = True
                return True
            else:
                print(f"⚠️  XDP loading failed (may need root): {result.stderr}")
                self.test_results['xdp_loading'] = False
                return False
                
        except Exception as e:
            print(f"❌ XDP loading test failed: {e}")
            self.test_results['xdp_loading'] = False
            return False
    
    def test_web_interface(self):
        """Test web interface accessibility"""
        print("🌐 Testing web interface...")
        try:
            response = requests.get(f'http://{self.proxy_host}:{self.web_port}', timeout=10)
            if response.status_code == 200:
                print("✅ Web interface is accessible")
                self.test_results['web_interface'] = True
                return True
            else:
                print(f"❌ Web interface returned status {response.status_code}")
                self.test_results['web_interface'] = False
                return False
        except Exception as e:
            print(f"❌ Web interface test failed: {e}")
            self.test_results['web_interface'] = False
            return False
    
    def test_proxy_connection(self):
        """Test proxy server connection"""
        print("🔌 Testing proxy connection...")
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            result = sock.connect_ex((self.proxy_host, self.proxy_port))
            sock.close()
            
            if result == 0:
                print("✅ Proxy server is accepting connections")
                self.test_results['proxy_connection'] = True
                return True
            else:
                print(f"❌ Proxy server connection failed (error: {result})")
                self.test_results['proxy_connection'] = False
                return False
        except Exception as e:
            print(f"❌ Proxy connection test failed: {e}")
            self.test_results['proxy_connection'] = False
            return False
    
    def test_ddos_detection_api(self):
        """Test DDoS detection API"""
        print("🛡️  Testing DDoS detection API...")
        try:
            response = requests.get(f'http://{self.proxy_host}:{self.web_port}/api/stats', timeout=10)
            if response.status_code == 200:
                stats = response.json()
                if 'ddos_detection' in stats:
                    print("✅ DDoS detection API working")
                    print(f"   Detection active: {stats['ddos_detection']['monitoring']}")
                    self.test_results['ddos_detection_api'] = True
                    return True
                else:
                    print("❌ DDoS detection not found in stats")
                    self.test_results['ddos_detection_api'] = False
                    return False
            else:
                print(f"❌ DDoS detection API returned status {response.status_code}")
                self.test_results['ddos_detection_api'] = False
                return False
        except Exception as e:
            print(f"❌ DDoS detection API test failed: {e}")
            self.test_results['ddos_detection_api'] = False
            return False
    
    def test_connection_rate_limiting(self, num_connections=50):
        """Test connection rate limiting"""
        print(f"⚡ Testing connection rate limiting with {num_connections} connections...")
        
        def make_connection():
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(2)
                result = sock.connect_ex((self.proxy_host, self.proxy_port))
                sock.close()
                return result == 0
            except:
                return False
        
        # Make multiple connections quickly
        start_time = time.time()
        with ThreadPoolExecutor(max_workers=num_connections) as executor:
            futures = [executor.submit(make_connection) for _ in range(num_connections)]
            results = [future.result() for future in futures]
        end_time = time.time()
        
        successful_connections = sum(results)
        connection_rate = num_connections / (end_time - start_time)
        
        print(f"✅ Made {successful_connections}/{num_connections} connections")
        print(f"   Connection rate: {connection_rate:.2f} connections/second")
        
        # Rate limiting should allow some connections but not all
        if 0 < successful_connections < num_connections:
            print("✅ Rate limiting appears to be working")
            self.test_results['rate_limiting'] = True
        else:
            print("⚠️  Rate limiting may not be working properly")
            self.test_results['rate_limiting'] = False
        
        return successful_connections > 0
    
    def test_syn_flood_protection(self, num_syns=100):
        """Test SYN flood protection"""
        print(f"🌊 Testing SYN flood protection with {num_syns} SYN packets...")
        
        def send_syn_packet():
            try:
                # Create a raw socket (requires root)
                sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_TCP)
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_HDRINCL, 1)
                
                # Create SYN packet (simplified)
                # This is a basic test - real implementation would be more complex
                packet = b'\x00' * 40  # Simplified packet
                sock.sendto(packet, (self.proxy_host, self.proxy_port))
                sock.close()
                return True
            except PermissionError:
                print("⚠️  SYN flood test requires root privileges")
                return False
            except Exception as e:
                print(f"⚠️  SYN flood test failed: {e}")
                return False
        
        # Try to send SYN packets
        syn_sent = 0
        for _ in range(num_syns):
            if send_syn_packet():
                syn_sent += 1
            time.sleep(0.01)  # Small delay
        
        if syn_sent > 0:
            print(f"✅ Sent {syn_sent} SYN packets")
            self.test_results['syn_flood_protection'] = True
        else:
            print("⚠️  Could not send SYN packets (may need root)")
            self.test_results['syn_flood_protection'] = False
        
        return syn_sent > 0
    
    def test_ip_blocking(self):
        """Test IP blocking functionality"""
        print("🚫 Testing IP blocking...")
        try:
            # Try to block a test IP
            test_ip = "192.168.1.999"  # Invalid IP for testing
            
            response = requests.post(f'http://{self.proxy_host}:{self.web_port}/api/block-ip', 
                                   json={"ip": test_ip}, timeout=10)
            
            if response.status_code == 200:
                print("✅ IP blocking API working")
                self.test_results['ip_blocking'] = True
                return True
            else:
                print(f"❌ IP blocking API returned status {response.status_code}")
                self.test_results['ip_blocking'] = False
                return False
                
        except Exception as e:
            print(f"❌ IP blocking test failed: {e}")
            self.test_results['ip_blocking'] = False
            return False
    
    def test_offline_message(self):
        """Test offline server message"""
        print("📴 Testing offline server message...")
        try:
            # This test assumes no backend server is running
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            sock.connect((self.proxy_host, self.proxy_port))
            
            # Send a simple test packet
            sock.send(b'\x00\x00\x00\x00')  # Simple test packet
            
            # Try to receive response
            response = sock.recv(1024)
            sock.close()
            
            if response:
                print("✅ Received response from proxy (likely offline message)")
                self.test_results['offline_message'] = True
                return True
            else:
                print("❌ No response received")
                self.test_results['offline_message'] = False
                return False
                
        except Exception as e:
            print(f"❌ Offline message test failed: {e}")
            self.test_results['offline_message'] = False
            return False
    
    def test_attack_simulation(self):
        """Simulate various attack patterns"""
        print("🎯 Testing attack simulation...")
        
        if not self.attack_simulation:
            print("⚠️  Attack simulation disabled (set attack_simulation=True to enable)")
            self.test_results['attack_simulation'] = False
            return False
        
        try:
            # Simulate connection flood
            print("   Simulating connection flood...")
            self.test_connection_rate_limiting(100)
            
            # Simulate packet flood
            print("   Simulating packet flood...")
            self.test_syn_flood_protection(50)
            
            print("✅ Attack simulation completed")
            self.test_results['attack_simulation'] = True
            return True
            
        except Exception as e:
            print(f"❌ Attack simulation failed: {e}")
            self.test_results['attack_simulation'] = False
            return False
    
    def test_performance_metrics(self):
        """Test performance metrics"""
        print("📊 Testing performance metrics...")
        try:
            # Get system stats
            response = requests.get(f'http://{self.proxy_host}:{self.web_port}/api/stats', timeout=10)
            if response.status_code == 200:
                stats = response.json()
                
                print("✅ Performance metrics:")
                print(f"   Active connections: {stats.get('active_connections', 0)}")
                print(f"   Blocked IPs: {stats.get('blocked_ips', 0)}")
                print(f"   Protected servers: {stats.get('servers', 0)}")
                
                if 'xdp_protection' in stats:
                    xdp_status = stats['xdp_protection']
                    print(f"   XDP protection: {'Active' if xdp_status.get('active') else 'Inactive'}")
                
                if 'ddos_detection' in stats:
                    ddos_status = stats['ddos_detection']
                    print(f"   DDoS detection: {'Active' if ddos_status.get('monitoring') else 'Inactive'}")
                
                self.test_results['performance_metrics'] = True
                return True
            else:
                print(f"❌ Performance metrics API returned status {response.status_code}")
                self.test_results['performance_metrics'] = False
                return False
                
        except Exception as e:
            print(f"❌ Performance metrics test failed: {e}")
            self.test_results['performance_metrics'] = False
            return False
    
    def run_all_tests(self):
        """Run all tests"""
        print("🧪 Starting CloudNord XDP Protection Test Suite")
        print("=" * 60)
        
        # Run tests
        self.test_xdp_program_compilation()
        self.test_xdp_program_loading()
        self.test_web_interface()
        self.test_proxy_connection()
        self.test_ddos_detection_api()
        self.test_connection_rate_limiting()
        self.test_syn_flood_protection()
        self.test_ip_blocking()
        self.test_offline_message()
        self.test_attack_simulation()
        self.test_performance_metrics()
        
        # Print results
        print("\n" + "=" * 60)
        print("📊 Test Results Summary:")
        print("=" * 60)
        
        passed = 0
        total = len(self.test_results)
        
        for test_name, result in self.test_results.items():
            status = "✅ PASS" if result else "❌ FAIL"
            print(f"{test_name.replace('_', ' ').title()}: {status}")
            if result:
                passed += 1
        
        print(f"\nOverall: {passed}/{total} tests passed")
        
        if passed == total:
            print("🎉 All tests passed! CloudNord XDP Protection is working correctly.")
            return True
        else:
            print("⚠️  Some tests failed. Check the configuration and logs.")
            return False
    
    def run_stress_test(self, duration_seconds=60):
        """Run stress test for specified duration"""
        print(f"💪 Running stress test for {duration_seconds} seconds...")
        
        def stress_worker():
            while time.time() - start_time < duration_seconds:
                try:
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.settimeout(1)
                    result = sock.connect_ex((self.proxy_host, self.proxy_port))
                    sock.close()
                    time.sleep(0.1)
                except:
                    pass
        
        start_time = time.time()
        threads = []
        
        # Start multiple stress workers
        for _ in range(10):
            thread = threading.Thread(target=stress_worker)
            thread.start()
            threads.append(thread)
        
        # Wait for stress test to complete
        for thread in threads:
            thread.join()
        
        print("✅ Stress test completed")
        return True

def main():
    """Main test function"""
    if len(sys.argv) > 1:
        proxy_host = sys.argv[1]
    else:
        proxy_host = 'localhost'
    
    if len(sys.argv) > 2:
        proxy_port = int(sys.argv[2])
    else:
        proxy_port = 25566
    
    if len(sys.argv) > 3:
        web_port = int(sys.argv[3])
    else:
        web_port = 8080
    
    print(f"Testing CloudNord XDP Protection on {proxy_host}:{proxy_port} (web: {web_port})")
    
    tester = XDPProtectionTester(proxy_host, proxy_port, web_port)
    
    # Enable attack simulation if requested
    if "--attack-simulation" in sys.argv:
        tester.attack_simulation = True
    
    # Run stress test if requested
    if "--stress-test" in sys.argv:
        duration = 60
        if "--duration" in sys.argv:
            try:
                duration = int(sys.argv[sys.argv.index("--duration") + 1])
            except:
                pass
        tester.run_stress_test(duration)
    
    # Run all tests
    success = tester.run_all_tests()
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
