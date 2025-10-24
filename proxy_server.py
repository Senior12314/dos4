#!/usr/bin/env python3
"""
Minecraft Proxy Server with XDP DDoS Protection
Protects Minecraft servers from DDoS attacks using XDP and UFW
"""

import asyncio
import socket
import struct
import json
import time
import logging
import subprocess
import threading
from typing import Dict, Optional, Tuple
import aiohttp
from aiohttp import web
import psutil
from xdp_loader import XDPManager
from ddos_detector import DDoSDetector

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('proxy.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class XDPProtection:
    """Advanced XDP-based DDoS protection"""
    
    def __init__(self, interface: str = "eth0"):
        self.interface = interface
        self.xdp_manager = XDPManager(interface)
        self.protection_active = False
        self.blocked_ips = set()
        self.connection_limits = {}
        self.rate_limits = {}
        
    def start_xdp_protection(self):
        """Start XDP protection"""
        try:
            if self.xdp_manager.start_protection():
                self.protection_active = True
                logger.info("XDP protection started successfully")
                return True
            else:
                logger.error("Failed to start XDP protection")
                return False
        except Exception as e:
            logger.error(f"Failed to start XDP protection: {e}")
            return False
    
    def stop_xdp_protection(self):
        """Stop XDP protection"""
        try:
            if self.xdp_manager.stop_protection():
                self.protection_active = False
                logger.info("XDP protection stopped successfully")
                return True
            else:
                logger.error("Failed to stop XDP protection")
                return False
        except Exception as e:
            logger.error(f"Failed to stop XDP protection: {e}")
            return False
    
    def get_xdp_status(self):
        """Get XDP protection status"""
        return self.xdp_manager.get_status()
    
    def block_ip(self, ip: str):
        """Block an IP address using XDP and UFW"""
        self.blocked_ips.add(ip)
        
        # Block using XDP
        if self.protection_active:
            self.xdp_manager.block_ip(ip)
        
        # Also add UFW rule as backup
        subprocess.run(['ufw', 'deny', 'from', ip], check=False)
        logger.info(f"Blocked IP: {ip}")
    
    def unblock_ip(self, ip: str):
        """Unblock an IP address"""
        self.blocked_ips.discard(ip)
        
        # Unblock using XDP
        if self.protection_active:
            self.xdp_manager.unblock_ip(ip)
        
        # Remove UFW rule
        subprocess.run(['ufw', 'delete', 'deny', 'from', ip], check=False)
        logger.info(f"Unblocked IP: {ip}")
    
    def whitelist_ip(self, ip: str):
        """Whitelist an IP address"""
        if self.protection_active:
            self.xdp_manager.whitelist_ip(ip)
        logger.info(f"Whitelisted IP: {ip}")
    
    def remove_whitelist_ip(self, ip: str):
        """Remove IP from whitelist"""
        if self.protection_active:
            self.xdp_manager.remove_whitelist_ip(ip)
        logger.info(f"Removed IP from whitelist: {ip}")

class UFWManager:
    """UFW Firewall Management"""
    
    def __init__(self):
        self.enabled = False
        
    def enable_ufw(self):
        """Enable UFW firewall"""
        try:
            subprocess.run(['ufw', '--force', 'enable'], check=True)
            self.enabled = True
            logger.info("UFW firewall enabled")
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to enable UFW: {e}")
    
    def allow_port(self, port: int, protocol: str = 'tcp'):
        """Allow specific port through firewall"""
        try:
            subprocess.run(['ufw', 'allow', f'{port}/{protocol}'], check=True)
            logger.info(f"Allowed port {port}/{protocol}")
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to allow port {port}: {e}")
    
    def deny_port(self, port: int, protocol: str = 'tcp'):
        """Deny specific port through firewall"""
        try:
            subprocess.run(['ufw', 'deny', f'{port}/{protocol}'], check=True)
            logger.info(f"Denied port {port}/{protocol}")
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to deny port {port}: {e}")

class MinecraftProxy:
    """Minecraft Proxy Server"""
    
    def __init__(self, config_file: str = 'config.json', interface: str = "eth0"):
        self.config_file = config_file
        self.config = self.load_config()
        self.interface = interface
        self.xdp_protection = XDPProtection(interface)
        self.ufw_manager = UFWManager()
        self.ddos_detector = DDoSDetector()
        self.connections = {}
        self.server_status = {}
        
    def load_config(self) -> Dict:
        """Load configuration from file"""
        try:
            with open(self.config_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            # Default configuration
            default_config = {
                "proxy_port": 25565,
                "web_port": 8080,
                "servers": {},
                "protection": {
                    "max_connections_per_ip": 10,
                    "rate_limit_per_minute": 100,
                    "auto_block_threshold": 50
                }
            }
            self.save_config(default_config)
            return default_config
    
    def save_config(self, config: Dict = None):
        """Save configuration to file"""
        if config is None:
            config = self.config
        with open(self.config_file, 'w') as f:
            json.dump(config, f, indent=2)
    
    def add_server(self, name: str, backend_ip: str, backend_port: int, proxy_port: int = None):
        """Add a new Minecraft server to protect"""
        if proxy_port is None:
            proxy_port = self.get_next_available_port()
        
        self.config["servers"][name] = {
            "backend_ip": backend_ip,
            "backend_port": backend_port,
            "proxy_port": proxy_port,
            "status": "online",
            "last_check": time.time()
        }
        
        # Allow proxy port through firewall
        self.ufw_manager.allow_port(proxy_port)
        
        self.save_config()
        logger.info(f"Added server {name}: {backend_ip}:{backend_port} -> :{proxy_port}")
        return proxy_port
    
    def remove_server(self, name: str):
        """Remove a server from protection"""
        if name in self.config["servers"]:
            server = self.config["servers"][name]
            # Deny proxy port
            self.ufw_manager.deny_port(server["proxy_port"])
            del self.config["servers"][name]
            self.save_config()
            logger.info(f"Removed server: {name}")
    
    def get_next_available_port(self) -> int:
        """Get next available port starting from 25566"""
        used_ports = {server["proxy_port"] for server in self.config["servers"].values()}
        port = 25566
        while port in used_ports:
            port += 1
        return port
    
    def check_server_status(self, backend_ip: str, backend_port: int) -> bool:
        """Check if backend server is online"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            result = sock.connect_ex((backend_ip, backend_port))
            sock.close()
            return result == 0
        except Exception:
            return False
    
    async def handle_minecraft_connection(self, reader, writer, server_name: str, server_config: Dict):
        """Handle incoming Minecraft connection"""
        client_addr = writer.get_extra_info('peername')
        client_ip = client_addr[0]
        
        logger.info(f"New connection from {client_ip} to {server_name}")
        
        # Check if IP is blocked
        if client_ip in self.xdp_protection.blocked_ips:
            logger.warning(f"Blocked IP {client_ip} tried to connect")
            writer.close()
            return
        
        # Check server status
        backend_online = self.check_server_status(
            server_config["backend_ip"], 
            server_config["backend_port"]
        )
        
        if not backend_online:
            # Send custom offline message
            offline_message = "§c§lProtected by CloudNord Protection\n§7Server is currently offline. Please try again later."
            # Minecraft protocol: send disconnect packet
            disconnect_packet = self.create_disconnect_packet(offline_message)
            writer.write(disconnect_packet)
            await writer.drain()
            writer.close()
            logger.info(f"Server {server_name} is offline, sent custom message")
            return
        
        # Connect to backend server
        try:
            backend_reader, backend_writer = await asyncio.open_connection(
                server_config["backend_ip"], 
                server_config["backend_port"]
            )
            
            # Update server status
            self.config["servers"][server_name]["status"] = "online"
            self.config["servers"][server_name]["last_check"] = time.time()
            
            # Start proxying data
            await asyncio.gather(
                self.proxy_data(reader, backend_writer, f"{client_ip} -> backend"),
                self.proxy_data(backend_reader, writer, f"backend -> {client_ip}")
            )
            
        except Exception as e:
            logger.error(f"Failed to connect to backend server: {e}")
            # Send offline message
            offline_message = "§c§lProtected by CloudNord Protection\n§7Connection failed. Please try again later."
            disconnect_packet = self.create_disconnect_packet(offline_message)
            writer.write(disconnect_packet)
            await writer.drain()
        
        finally:
            writer.close()
    
    def create_disconnect_packet(self, message: str) -> bytes:
        """Create Minecraft disconnect packet"""
        # Simplified disconnect packet
        # In real implementation, this would follow Minecraft protocol exactly
        message_bytes = message.encode('utf-8')
        packet_length = len(message_bytes) + 1
        packet = struct.pack('>B', packet_length)  # Packet length
        packet += struct.pack('>B', 0x00)  # Disconnect packet ID
        packet += message_bytes
        return packet
    
    async def proxy_data(self, reader, writer, direction: str):
        """Proxy data between client and server"""
        try:
            while True:
                data = await reader.read(4096)
                if not data:
                    break
                writer.write(data)
                await writer.drain()
        except Exception as e:
            logger.debug(f"Proxy connection closed ({direction}): {e}")
        finally:
            writer.close()
    
    async def start_proxy_server(self, server_name: str, server_config: Dict):
        """Start proxy server for a specific Minecraft server"""
        port = server_config["proxy_port"]
        
        async def handle_connection(reader, writer):
            await self.handle_minecraft_connection(reader, writer, server_name, server_config)
        
        server = await asyncio.start_server(handle_connection, '0.0.0.0', port)
        logger.info(f"Started proxy server for {server_name} on port {port}")
        
        async with server:
            await server.serve_forever()
    
    async def start_all_proxies(self):
        """Start all proxy servers"""
        tasks = []
        for server_name, server_config in self.config["servers"].items():
            task = asyncio.create_task(
                self.start_proxy_server(server_name, server_config)
            )
            tasks.append(task)
        
        if tasks:
            await asyncio.gather(*tasks)
        else:
            logger.info("No servers configured, waiting...")
            await asyncio.sleep(60)

class WebInterface:
    """Web management interface"""
    
    def __init__(self, proxy: MinecraftProxy):
        self.proxy = proxy
        self.app = web.Application()
        self.setup_routes()
    
    def setup_routes(self):
        """Setup web routes"""
        self.app.router.add_get('/', self.dashboard)
        self.app.router.add_get('/api/servers', self.get_servers)
        self.app.router.add_post('/api/servers', self.add_server)
        self.app.router.add_delete('/api/servers/{name}', self.remove_server)
        self.app.router.add_get('/api/stats', self.get_stats)
        self.app.router.add_post('/api/block-ip', self.block_ip)
        self.app.router.add_static('/', path='web/', name='static')
    
    async def dashboard(self, request):
        """Main dashboard page"""
        html = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>CloudNord Protection - Minecraft DDoS Protection</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #1a1a1a; color: #fff; }
        .container { max-width: 1200px; margin: 0 auto; padding: 20px; }
        .header { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 20px; border-radius: 10px; margin-bottom: 20px; }
        .header h1 { font-size: 2.5em; margin-bottom: 10px; }
        .header p { opacity: 0.9; }
        .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; margin-bottom: 30px; }
        .stat-card { background: #2a2a2a; padding: 20px; border-radius: 10px; text-align: center; }
        .stat-card h3 { color: #667eea; margin-bottom: 10px; }
        .stat-card .value { font-size: 2em; font-weight: bold; }
        .servers { background: #2a2a2a; padding: 20px; border-radius: 10px; margin-bottom: 20px; }
        .server-item { background: #3a3a3a; padding: 15px; margin: 10px 0; border-radius: 8px; display: flex; justify-content: space-between; align-items: center; }
        .server-info h4 { color: #667eea; margin-bottom: 5px; }
        .server-status { padding: 5px 10px; border-radius: 5px; font-size: 0.9em; }
        .status-online { background: #4caf50; color: white; }
        .status-offline { background: #f44336; color: white; }
        .add-server { background: #2a2a2a; padding: 20px; border-radius: 10px; }
        .form-group { margin-bottom: 15px; }
        .form-group label { display: block; margin-bottom: 5px; color: #667eea; }
        .form-group input { width: 100%; padding: 10px; border: 1px solid #555; border-radius: 5px; background: #3a3a3a; color: white; }
        .btn { background: #667eea; color: white; padding: 10px 20px; border: none; border-radius: 5px; cursor: pointer; font-size: 1em; }
        .btn:hover { background: #5a6fd8; }
        .btn-danger { background: #f44336; }
        .btn-danger:hover { background: #d32f2f; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🛡️ CloudNord Protection</h1>
            <p>Advanced Minecraft DDoS Protection with XDP & UFW</p>
        </div>
        
        <div class="stats">
            <div class="stat-card">
                <h3>Protected Servers</h3>
                <div class="value" id="server-count">0</div>
            </div>
            <div class="stat-card">
                <h3>Blocked IPs</h3>
                <div class="value" id="blocked-count">0</div>
            </div>
            <div class="stat-card">
                <h3>Active Connections</h3>
                <div class="value" id="connections">0</div>
            </div>
            <div class="stat-card">
                <h3>Uptime</h3>
                <div class="value" id="uptime">0h 0m</div>
            </div>
        </div>
        
        <div class="servers">
            <h2>Protected Servers</h2>
            <div id="servers-list"></div>
        </div>
        
        <div class="add-server">
            <h2>Add New Server</h2>
            <form id="add-server-form">
                <div class="form-group">
                    <label for="server-name">Server Name:</label>
                    <input type="text" id="server-name" required>
                </div>
                <div class="form-group">
                    <label for="backend-ip">Backend IP:</label>
                    <input type="text" id="backend-ip" required>
                </div>
                <div class="form-group">
                    <label for="backend-port">Backend Port:</label>
                    <input type="number" id="backend-port" value="25565" required>
                </div>
                <div class="form-group">
                    <label for="proxy-port">Proxy Port (optional):</label>
                    <input type="number" id="proxy-port" placeholder="Auto-assign">
                </div>
                <button type="submit" class="btn">Add Server</button>
            </form>
        </div>
    </div>
    
    <script>
        let startTime = Date.now();
        
        function updateUptime() {
            const uptime = Date.now() - startTime;
            const hours = Math.floor(uptime / 3600000);
            const minutes = Math.floor((uptime % 3600000) / 60000);
            document.getElementById('uptime').textContent = `${hours}h ${minutes}m`;
        }
        
        async function loadServers() {
            try {
                const response = await fetch('/api/servers');
                const servers = await response.json();
                
                const serversList = document.getElementById('servers-list');
                serversList.innerHTML = '';
                
                document.getElementById('server-count').textContent = Object.keys(servers).length;
                
                for (const [name, server] of Object.entries(servers)) {
                    const serverDiv = document.createElement('div');
                    serverDiv.className = 'server-item';
                    serverDiv.innerHTML = `
                        <div class="server-info">
                            <h4>${name}</h4>
                            <p>Backend: ${server.backend_ip}:${server.backend_port}</p>
                            <p>Proxy: ${window.location.hostname}:${server.proxy_port}</p>
                        </div>
                        <div>
                            <span class="server-status ${server.status === 'online' ? 'status-online' : 'status-offline'}">
                                ${server.status}
                            </span>
                            <button class="btn btn-danger" onclick="removeServer('${name}')">Remove</button>
                        </div>
                    `;
                    serversList.appendChild(serverDiv);
                }
            } catch (error) {
                console.error('Failed to load servers:', error);
            }
        }
        
        async function addServer(event) {
            event.preventDefault();
            
            const formData = {
                name: document.getElementById('server-name').value,
                backend_ip: document.getElementById('backend-ip').value,
                backend_port: parseInt(document.getElementById('backend-port').value),
                proxy_port: document.getElementById('proxy-port').value ? parseInt(document.getElementById('proxy-port').value) : null
            };
            
            try {
                const response = await fetch('/api/servers', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(formData)
                });
                
                if (response.ok) {
                    document.getElementById('add-server-form').reset();
                    loadServers();
                    alert('Server added successfully!');
                } else {
                    alert('Failed to add server');
                }
            } catch (error) {
                console.error('Failed to add server:', error);
                alert('Failed to add server');
            }
        }
        
        async function removeServer(name) {
            if (!confirm(`Are you sure you want to remove server "${name}"?`)) return;
            
            try {
                const response = await fetch(`/api/servers/${name}`, { method: 'DELETE' });
                if (response.ok) {
                    loadServers();
                } else {
                    alert('Failed to remove server');
                }
            } catch (error) {
                console.error('Failed to remove server:', error);
                alert('Failed to remove server');
            }
        }
        
        document.getElementById('add-server-form').addEventListener('submit', addServer);
        
        // Load initial data
        loadServers();
        updateUptime();
        setInterval(updateUptime, 60000);
        setInterval(loadServers, 30000);
    </script>
</body>
</html>
        """
        return web.Response(text=html, content_type='text/html')
    
    async def get_servers(self, request):
        """Get all servers"""
        return web.json_response(self.proxy.config["servers"])
    
    async def add_server(self, request):
        """Add a new server"""
        try:
            data = await request.json()
            proxy_port = self.proxy.add_server(
                data["name"],
                data["backend_ip"],
                data["backend_port"],
                data.get("proxy_port")
            )
            return web.json_response({"success": True, "proxy_port": proxy_port})
        except Exception as e:
            return web.json_response({"success": False, "error": str(e)}, status=400)
    
    async def remove_server(self, request):
        """Remove a server"""
        try:
            name = request.match_info["name"]
            self.proxy.remove_server(name)
            return web.json_response({"success": True})
        except Exception as e:
            return web.json_response({"success": False, "error": str(e)}, status=400)
    
    async def get_stats(self, request):
        """Get system statistics"""
        xdp_status = self.proxy.xdp_protection.get_xdp_status()
        ddos_stats = self.proxy.ddos_detector.get_detection_stats()
        stats = {
            "blocked_ips": len(self.proxy.xdp_protection.blocked_ips),
            "active_connections": len(self.proxy.connections),
            "servers": len(self.proxy.config["servers"]),
            "xdp_protection": {
                "active": self.proxy.xdp_protection.protection_active,
                "status": xdp_status
            },
            "ddos_detection": ddos_stats,
            "recent_attacks": self.proxy.ddos_detector.get_recent_attacks(5),
            "top_attacking_ips": self.proxy.ddos_detector.get_top_attacking_ips(5)
        }
        return web.json_response(stats)
    
    async def block_ip(self, request):
        """Block an IP address"""
        try:
            data = await request.json()
            ip = data["ip"]
            self.proxy.xdp_protection.block_ip(ip)
            return web.json_response({"success": True})
        except Exception as e:
            return web.json_response({"success": False, "error": str(e)}, status=400)

async def main():
    """Main function"""
    logger.info("Starting CloudNord Protection System...")
    
    # Get network interface (default to eth0)
    interface = "eth0"
    try:
        # Try to detect the main network interface
        result = subprocess.run(['ip', 'route', 'show', 'default'], 
                              capture_output=True, text=True, check=True)
        for line in result.stdout.split('\n'):
            if 'dev' in line:
                interface = line.split('dev')[1].split()[0]
                break
    except:
        logger.warning(f"Could not detect network interface, using default: {interface}")
    
    # Initialize proxy
    proxy = MinecraftProxy(interface=interface)
    
    # Enable UFW
    proxy.ufw_manager.enable_ufw()
    
    # Start XDP protection
    if proxy.xdp_protection.start_xdp_protection():
        logger.info("XDP protection started successfully")
    else:
        logger.warning("XDP protection failed to start, continuing with UFW only")
    
    # Start DDoS detection
    proxy.ddos_detector.start_monitoring()
    logger.info("DDoS detection started successfully")
    
    # Start web interface
    web_interface = WebInterface(proxy)
    web_runner = web.AppRunner(web_interface.app)
    await web_runner.setup()
    web_site = web.TCPSite(web_runner, '0.0.0.0', proxy.config["web_port"])
    await web_site.start()
    
    logger.info(f"Web interface started on port {proxy.config['web_port']}")
    logger.info("CloudNord Protection System is ready!")
    logger.info(f"Network interface: {interface}")
    logger.info(f"XDP protection: {'Active' if proxy.xdp_protection.protection_active else 'Inactive'}")
    
    # Start proxy servers
    await proxy.start_all_proxies()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutting down CloudNord Protection System...")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
