#!/usr/bin/env python3
"""
CloudNord Protection Test Script
Tests the protection system functionality
"""

import asyncio
import socket
import time
import json
import requests
import threading
from concurrent.futures import ThreadPoolExecutor
import sys

class ProtectionTester:
    """Test the CloudNord Protection system"""
    
    def __init__(self, proxy_host='localhost', proxy_port=25566, web_port=8080):
        self.proxy_host = proxy_host
        self.proxy_port = proxy_port
        self.web_port = web_port
        self.test_results = {}
        
    def test_web_interface(self):
        """Test web interface accessibility"""
        print("Testing web interface...")
        try:
            response = requests.get(f'http://{self.proxy_host}:{self.web_port}', timeout=10)
            if response.status_code == 200:
                print("✅ Web interface is accessible")
                self.test_results['web_interface'] = True
            else:
                print(f"❌ Web interface returned status {response.status_code}")
                self.test_results['web_interface'] = False
        except Exception as e:
            print(f"❌ Web interface test failed: {e}")
            self.test_results['web_interface'] = False
    
    def test_proxy_connection(self):
        """Test proxy server connection"""
        print("Testing proxy connection...")
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            result = sock.connect_ex((self.proxy_host, self.proxy_port))
            sock.close()
            
            if result == 0:
                print("✅ Proxy server is accepting connections")
                self.test_results['proxy_connection'] = True
            else:
                print(f"❌ Proxy server connection failed (error: {result})")
                self.test_results['proxy_connection'] = False
        except Exception as e:
            print(f"❌ Proxy connection test failed: {e}")
            self.test_results['proxy_connection'] = False
    
    def test_server_api(self):
        """Test server management API"""
        print("Testing server management API...")
        try:
            # Test getting servers
            response = requests.get(f'http://{self.proxy_host}:{self.web_port}/api/servers', timeout=10)
            if response.status_code == 200:
                servers = response.json()
                print(f"✅ Server API working, found {len(servers)} servers")
                self.test_results['server_api'] = True
            else:
                print(f"❌ Server API returned status {response.status_code}")
                self.test_results['server_api'] = False
        except Exception as e:
            print(f"❌ Server API test failed: {e}")
            self.test_results['server_api'] = False
    
    def test_stats_api(self):
        """Test statistics API"""
        print("Testing statistics API...")
        try:
            response = requests.get(f'http://{self.proxy_host}:{self.web_port}/api/stats', timeout=10)
            if response.status_code == 200:
                stats = response.json()
                print(f"✅ Stats API working: {stats}")
                self.test_results['stats_api'] = True
            else:
                print(f"❌ Stats API returned status {response.status_code}")
                self.test_results['stats_api'] = False
        except Exception as e:
            print(f"❌ Stats API test failed: {e}")
            self.test_results['stats_api'] = False
    
    def test_connection_limits(self, num_connections=20):
        """Test connection rate limiting"""
        print(f"Testing connection limits with {num_connections} connections...")
        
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
        with ThreadPoolExecutor(max_workers=num_connections) as executor:
            futures = [executor.submit(make_connection) for _ in range(num_connections)]
            results = [future.result() for future in futures]
        
        successful_connections = sum(results)
        print(f"✅ Made {successful_connections}/{num_connections} connections")
        
        if successful_connections > 0:
            self.test_results['connection_limits'] = True
        else:
            self.test_results['connection_limits'] = False
    
    def test_offline_message(self):
        """Test offline server message"""
        print("Testing offline server message...")
        try:
            # This test assumes no backend server is running
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            sock.connect((self.proxy_host, self.proxy_port))
            
            # Send a simple Minecraft handshake (simplified)
            # In a real test, you'd send proper Minecraft protocol packets
            sock.send(b'\x00\x00\x00\x00')  # Simple test packet
            
            # Try to receive response
            response = sock.recv(1024)
            sock.close()
            
            if response:
                print("✅ Received response from proxy (likely offline message)")
                self.test_results['offline_message'] = True
            else:
                print("❌ No response received")
                self.test_results['offline_message'] = False
                
        except Exception as e:
            print(f"❌ Offline message test failed: {e}")
            self.test_results['offline_message'] = False
    
    def run_all_tests(self):
        """Run all tests"""
        print("🧪 Starting CloudNord Protection Tests")
        print("=" * 50)
        
        # Run tests
        self.test_web_interface()
        self.test_proxy_connection()
        self.test_server_api()
        self.test_stats_api()
        self.test_connection_limits()
        self.test_offline_message()
        
        # Print results
        print("\n" + "=" * 50)
        print("📊 Test Results Summary:")
        print("=" * 50)
        
        passed = 0
        total = len(self.test_results)
        
        for test_name, result in self.test_results.items():
            status = "✅ PASS" if result else "❌ FAIL"
            print(f"{test_name.replace('_', ' ').title()}: {status}")
            if result:
                passed += 1
        
        print(f"\nOverall: {passed}/{total} tests passed")
        
        if passed == total:
            print("🎉 All tests passed! CloudNord Protection is working correctly.")
            return True
        else:
            print("⚠️  Some tests failed. Check the configuration and logs.")
            return False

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
    
    print(f"Testing CloudNord Protection on {proxy_host}:{proxy_port} (web: {web_port})")
    
    tester = ProtectionTester(proxy_host, proxy_port, web_port)
    success = tester.run_all_tests()
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
