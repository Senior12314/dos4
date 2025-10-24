#!/bin/bash

# CloudNord Protection - Advanced Installation Script
# Complete eBPF XDP + DDoS Protection System for Minecraft Servers

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Configuration
INSTALL_DIR="/opt/cloudnord-protection"
SERVICE_USER="cloudnord"
PYTHON_VERSION="3.8"
KERNEL_VERSION=$(uname -r)

# Logging
LOG_FILE="/var/log/cloudnord-install.log"

log() {
    echo -e "${GREEN}[$(date '+%Y-%m-%d %H:%M:%S')]${NC} $1" | tee -a "$LOG_FILE"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1" | tee -a "$LOG_FILE"
    exit 1
}

warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1" | tee -a "$LOG_FILE"
}

info() {
    echo -e "${BLUE}[INFO]${NC} $1" | tee -a "$LOG_FILE"
}

success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1" | tee -a "$LOG_FILE"
}

# Banner
show_banner() {
    echo -e "${CYAN}"
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║                                                              ║"
    echo "║              🛡️  CloudNord Protection System                ║"
    echo "║                                                              ║"
    echo "║           Advanced eBPF XDP + DDoS Protection                ║"
    echo "║              for Minecraft Servers                           ║"
    echo "║                                                              ║"
    echo "║  Features:                                                   ║"
    echo "║  • eBPF XDP Kernel-Level Protection                         ║"
    echo "║  • Advanced DDoS Detection & Mitigation                     ║"
    echo "║  • UFW Firewall Integration                                  ║"
    echo "║  • Real-time Attack Monitoring                              ║"
    echo "║  • Web Management Interface                                  ║"
    echo "║  • Automatic IP Blocking                                     ║"
    echo "║                                                              ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

# Check if running as root
check_root() {
    if [[ $EUID -ne 0 ]]; then
        error "This script must be run as root (use sudo)"
    fi
}

# Check system requirements
check_system() {
    log "Checking system requirements..."
    
    # Check OS
    if [[ ! -f /etc/os-release ]]; then
        error "Cannot determine operating system"
    fi
    
    source /etc/os-release
    info "Detected OS: $NAME $VERSION"
    
    # Check if Ubuntu/Debian
    if [[ "$ID" != "ubuntu" && "$ID" != "debian" ]]; then
        warning "This script is optimized for Ubuntu/Debian. Other distributions may work but are not tested."
    fi
    
    # Check architecture
    ARCH=$(uname -m)
    if [[ "$ARCH" != "x86_64" ]]; then
        warning "This script is optimized for x86_64 architecture. Other architectures may work but are not tested."
    fi
    
    # Check kernel version
    KERNEL_MAJOR=$(echo $KERNEL_VERSION | cut -d. -f1)
    KERNEL_MINOR=$(echo $KERNEL_VERSION | cut -d. -f2)
    
    if [[ $KERNEL_MAJOR -lt 4 || ($KERNEL_MAJOR -eq 4 && $KERNEL_MINOR -lt 15) ]]; then
        error "Kernel version $KERNEL_VERSION is too old. XDP requires kernel 4.15+"
    fi
    
    info "Kernel version: $KERNEL_VERSION ✓"
    
    # Check available memory
    MEMORY_GB=$(free -g | awk '/^Mem:/{print $2}')
    if [[ $MEMORY_GB -lt 2 ]]; then
        warning "System has less than 2GB RAM. Performance may be affected."
    fi
    
    # Check disk space
    DISK_SPACE=$(df / | awk 'NR==2{print $4}')
    if [[ $DISK_SPACE -lt 2097152 ]]; then  # 2GB in KB
        warning "Less than 2GB disk space available. Installation may fail."
    fi
    
    success "System requirements check completed"
}

# Update system packages
update_system() {
    log "Updating system packages..."
    
    apt-get update -y
    apt-get upgrade -y
    
    # Install essential packages
    apt-get install -y \
        python3 \
        python3-pip \
        python3-venv \
        python3-dev \
        build-essential \
        ufw \
        iptables \
        netstat-nat \
        curl \
        wget \
        git \
        htop \
        vim \
        unzip \
        software-properties-common \
        apt-transport-https \
        ca-certificates \
        gnupg \
        lsb-release \
        linux-headers-$(uname -r) \
        clang \
        llvm \
        libbpf-dev \
        iproute2 \
        bpftool \
        libelf-dev \
        zlib1g-dev \
        libc6-dev-i386 \
        lib32z1 \
        lib32ncurses5 \
        lib32stdc++6 \
        libssl-dev \
        libffi-dev \
        python3-setuptools \
        python3-wheel
}

# Install Python dependencies
install_python_deps() {
    log "Installing Python dependencies..."
    
    # Create virtual environment
    python3 -m venv "$INSTALL_DIR/venv"
    source "$INSTALL_DIR/venv/bin/activate"
    
    # Upgrade pip
    pip install --upgrade pip
    
    # Install required packages
    pip install \
        aiohttp \
        psutil \
        numpy \
        requests \
        asyncio \
        struct \
        json \
        time \
        logging \
        subprocess \
        threading \
        typing \
        ipaddress \
        ctypes \
        collections \
        statistics \
        datetime
}

# Create service user
create_service_user() {
    log "Creating service user..."
    
    if ! id "$SERVICE_USER" &>/dev/null; then
        useradd -r -s /bin/false -d "$INSTALL_DIR" "$SERVICE_USER"
        info "Created user: $SERVICE_USER"
    else
        info "User $SERVICE_USER already exists"
    fi
}

# Install and configure XDP tools
install_xdp_tools() {
    log "Installing and configuring XDP tools..."
    
    # Check if bpftool is available
    if ! command -v bpftool &> /dev/null; then
        warning "bpftool not found, installing from source..."
        
        # Install bpftool from source
        cd /tmp
        git clone https://github.com/libbpf/bpftool.git
        cd bpftool/src
        make
        make install
        cd /
        rm -rf /tmp/bpftool
    fi
    
    # Verify XDP tools
    if ! command -v clang &> /dev/null; then
        error "Clang compiler not found. Please install build-essential package."
    fi
    
    if ! command -v llc &> /dev/null; then
        error "LLVM compiler not found. Please install llvm package."
    fi
    
    success "XDP tools installed and configured"
}

# Configure UFW firewall
configure_ufw() {
    log "Configuring UFW firewall..."
    
    # Reset UFW to default state
    ufw --force reset
    
    # Set default policies
    ufw default deny incoming
    ufw default allow outgoing
    
    # Allow SSH (important!)
    ufw allow ssh
    
    # Allow web interface
    ufw allow 8080/tcp
    
    # Allow Minecraft proxy ports (25565-25575)
    for port in {25565..25575}; do
        ufw allow $port/tcp
    done
    
    # Enable UFW
    ufw --force enable
    
    success "UFW firewall configured and enabled"
}

# Create systemd service
create_systemd_service() {
    log "Creating systemd service..."
    
    cat > /etc/systemd/system/cloudnord-protection.service << EOF
[Unit]
Description=CloudNord Protection - Advanced Minecraft DDoS Protection
After=network.target
Wants=network.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$INSTALL_DIR
Environment=PATH=$INSTALL_DIR/venv/bin
ExecStart=$INSTALL_DIR/venv/bin/python $INSTALL_DIR/proxy_server.py
ExecReload=/bin/kill -HUP \$MAINPID
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal
SyslogIdentifier=cloudnord-protection

# Security settings
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$INSTALL_DIR
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW CAP_SYS_ADMIN

[Install]
WantedBy=multi-user.target
EOF

    # Reload systemd and enable service
    systemctl daemon-reload
    systemctl enable cloudnord-protection.service
    
    success "Systemd service created and enabled"
}

# Setup log rotation
setup_log_rotation() {
    log "Setting up log rotation..."
    
    cat > /etc/logrotate.d/cloudnord-protection << EOF
/var/log/cloudnord-protection.log {
    daily
    missingok
    rotate 30
    compress
    delaycompress
    notifempty
    create 644 $SERVICE_USER $SERVICE_USER
    postrotate
        systemctl reload cloudnord-protection.service > /dev/null 2>&1 || true
    endscript
}
EOF

    success "Log rotation configured"
}

# Create configuration files
create_config_files() {
    log "Creating configuration files..."
    
    # Main configuration
    cat > "$INSTALL_DIR/config.json" << EOF
{
  "proxy_port": 25565,
  "web_port": 8080,
  "servers": {},
  "protection": {
    "max_connections_per_ip": 10,
    "rate_limit_per_minute": 100,
    "auto_block_threshold": 50
  },
  "xdp_protection": {
    "enabled": true,
    "interface": "eth0",
    "max_connections_per_ip": 10,
    "max_packets_per_second": 1000,
    "max_syn_rate": 50,
    "block_duration_seconds": 300
  }
}
EOF

    # Firewall configuration
    cat > "$INSTALL_DIR/firewall_config.json" << EOF
{
  "default_policy": "deny",
  "allowed_ports": [22, 80, 443, 8080, 25565],
  "rate_limits": {
    "max_connections_per_ip": 10,
    "max_connections_per_minute": 100,
    "block_duration_minutes": 60
  },
  "ddos_protection": {
    "enabled": true,
    "threshold_connections": 50,
    "threshold_packets_per_second": 1000,
    "auto_block": true
  },
  "whitelist": [],
  "blacklist": []
}
EOF

    # XDP configuration
    cat > "$INSTALL_DIR/xdp_config.json" << EOF
{
  "interface": "eth0",
  "max_connections_per_ip": 10,
  "max_packets_per_second": 1000,
  "max_syn_rate": 50,
  "block_duration_seconds": 300,
  "whitelist_size": 1000,
  "blacklist_size": 10000,
  "minecraft_ports": [25565, 25566, 25567, 25568, 25569, 25570],
  "protection_enabled": true,
  "auto_block": true,
  "whitelist": [],
  "blacklist": []
}
EOF

    # DDoS detection configuration
    cat > "$INSTALL_DIR/ddos_config.json" << EOF
{
  "detection_enabled": true,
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
  "auto_block": true,
  "block_duration": 300,
  "whitelist": [],
  "blacklist": [],
  "alert_webhooks": [],
  "log_attacks": true
}
EOF

    # Set proper permissions
    chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
    chmod 600 "$INSTALL_DIR"/*.json
    
    success "Configuration files created"
}

# Create management scripts
create_management_scripts() {
    log "Creating management scripts..."
    
    # Start script
    cat > "$INSTALL_DIR/start.sh" << 'EOF'
#!/bin/bash
echo "Starting CloudNord Protection..."
systemctl start cloudnord-protection.service
systemctl status cloudnord-protection.service
EOF

    # Stop script
    cat > "$INSTALL_DIR/stop.sh" << 'EOF'
#!/bin/bash
echo "Stopping CloudNord Protection..."
systemctl stop cloudnord-protection.service
EOF

    # Status script
    cat > "$INSTALL_DIR/status.sh" << 'EOF'
#!/bin/bash
echo "CloudNord Protection Status:"
systemctl status cloudnord-protection.service
echo ""
echo "UFW Status:"
ufw status verbose
echo ""
echo "XDP Program Status:"
ip link show | grep xdp
echo ""
echo "Active Connections:"
netstat -tn | grep ESTABLISHED | wc -l
echo ""
echo "DDoS Detection Status:"
journalctl -u cloudnord-protection.service --since "5 minutes ago" | grep -i "ddos\|attack" | tail -5
EOF

    # Restart script
    cat > "$INSTALL_DIR/restart.sh" << 'EOF'
#!/bin/bash
echo "Restarting CloudNord Protection..."
systemctl restart cloudnord-protection.service
systemctl status cloudnord-protection.service
EOF

    # XDP management script
    cat > "$INSTALL_DIR/xdp_control.sh" << 'EOF'
#!/bin/bash
case "$1" in
    start)
        echo "Starting XDP protection..."
        ip link set dev eth0 xdp obj xdp_minecraft_protection.o sec xdp
        ;;
    stop)
        echo "Stopping XDP protection..."
        ip link set dev eth0 xdp off
        ;;
    reload)
        echo "Reloading XDP protection..."
        ip link set dev eth0 xdp off
        sleep 1
        ip link set dev eth0 xdp obj xdp_minecraft_protection.o sec xdp
        ;;
    status)
        echo "XDP Status:"
        ip link show | grep xdp
        echo ""
        echo "BPF Programs:"
        bpftool prog show
        ;;
    *)
        echo "Usage: $0 {start|stop|reload|status}"
        exit 1
        ;;
esac
EOF

    # Make scripts executable
    chmod +x "$INSTALL_DIR"/*.sh
    chown "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"/*.sh
    
    success "Management scripts created"
}

# Setup monitoring
setup_monitoring() {
    log "Setting up monitoring..."
    
    # Create monitoring script
    cat > "$INSTALL_DIR/monitor.sh" << 'EOF'
#!/bin/bash

# CloudNord Protection Advanced Monitoring Script

LOG_FILE="/var/log/cloudnord-monitor.log"
DATE=$(date '+%Y-%m-%d %H:%M:%S')

# Check service status
if ! systemctl is-active --quiet cloudnord-protection.service; then
    echo "[$DATE] WARNING: CloudNord Protection service is not running" >> "$LOG_FILE"
    systemctl restart cloudnord-protection.service
fi

# Check UFW status
if ! ufw status | grep -q "Status: active"; then
    echo "[$DATE] WARNING: UFW firewall is not active" >> "$LOG_FILE"
    ufw --force enable
fi

# Check XDP program status
if ! ip link show | grep -q "xdp"; then
    echo "[$DATE] WARNING: XDP program is not loaded" >> "$LOG_FILE"
fi

# Check disk space
DISK_USAGE=$(df / | awk 'NR==2{print $5}' | sed 's/%//')
if [ "$DISK_USAGE" -gt 90 ]; then
    echo "[$DATE] WARNING: Disk usage is ${DISK_USAGE}%" >> "$LOG_FILE"
fi

# Check memory usage
MEMORY_USAGE=$(free | awk 'NR==2{printf "%.0f", $3*100/$2}')
if [ "$MEMORY_USAGE" -gt 90 ]; then
    echo "[$DATE] WARNING: Memory usage is ${MEMORY_USAGE}%" >> "$LOG_FILE"
fi

# Check for blocked IPs
BLOCKED_COUNT=$(ufw status | grep -c "DENY")
echo "[$DATE] INFO: $BLOCKED_COUNT IPs currently blocked" >> "$LOG_FILE"

# Check for recent attacks
ATTACK_COUNT=$(journalctl -u cloudnord-protection.service --since "5 minutes ago" | grep -c "attack\|ddos")
if [ "$ATTACK_COUNT" -gt 0 ]; then
    echo "[$DATE] WARNING: $ATTACK_COUNT attacks detected in last 5 minutes" >> "$LOG_FILE"
fi
EOF

    chmod +x "$INSTALL_DIR/monitor.sh"
    
    # Add to crontab
    (crontab -l 2>/dev/null; echo "*/5 * * * * $INSTALL_DIR/monitor.sh") | crontab -
    
    success "Advanced monitoring setup completed"
}

# Create web directory
create_web_directory() {
    log "Creating web interface directory..."
    
    mkdir -p "$INSTALL_DIR/web"
    
    # Create a simple index page
    cat > "$INSTALL_DIR/web/index.html" << 'EOF'
<!DOCTYPE html>
<html>
<head>
    <title>CloudNord Protection</title>
    <meta http-equiv="refresh" content="0; url=http://localhost:8080">
</head>
<body>
    <p>Redirecting to CloudNord Protection Dashboard...</p>
    <p>If you are not redirected automatically, <a href="http://localhost:8080">click here</a>.</p>
</body>
</html>
EOF

    chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR/web"
    
    success "Web directory created"
}

# Final setup and start
final_setup() {
    log "Performing final setup..."
    
    # Set proper ownership
    chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
    
    # Start the service
    systemctl start cloudnord-protection.service
    
    # Wait a moment for service to start
    sleep 5
    
    # Check if service is running
    if systemctl is-active --quiet cloudnord-protection.service; then
        success "CloudNord Protection service started successfully!"
    else
        error "Failed to start CloudNord Protection service"
    fi
    
    # Show status
    info "Service Status:"
    systemctl status cloudnord-protection.service --no-pager
    
    # Show firewall status
    info "Firewall Status:"
    ufw status
    
    # Show XDP status
    info "XDP Status:"
    ip link show | grep xdp || echo "XDP not loaded (this is normal if interface detection failed)"
    
    # Show access information
    log "Installation completed successfully!"
    echo ""
    echo -e "${GREEN}=== CloudNord Protection Installation Complete ===${NC}"
    echo ""
    echo -e "${BLUE}Web Interface:${NC} http://$(hostname -I | awk '{print $1}'):8080"
    echo -e "${BLUE}Service Status:${NC} systemctl status cloudnord-protection"
    echo -e "${BLUE}Service Logs:${NC} journalctl -u cloudnord-protection -f"
    echo -e "${BLUE}Management Scripts:${NC} $INSTALL_DIR/"
    echo -e "${BLUE}XDP Control:${NC} $INSTALL_DIR/xdp_control.sh"
    echo ""
    echo -e "${YELLOW}Protection Features:${NC}"
    echo "• eBPF XDP Kernel-Level Protection"
    echo "• Advanced DDoS Detection & Mitigation"
    echo "• UFW Firewall Integration"
    echo "• Real-time Attack Monitoring"
    echo "• Automatic IP Blocking"
    echo "• Web Management Interface"
    echo ""
    echo -e "${YELLOW}Next Steps:${NC}"
    echo "1. Open the web interface to add your Minecraft servers"
    echo "2. Configure your Minecraft clients to connect to the proxy IP and ports"
    echo "3. Monitor the protection status through the web interface"
    echo "4. Check logs for any issues: journalctl -u cloudnord-protection -f"
    echo ""
    echo -e "${GREEN}Your Minecraft servers are now protected with enterprise-grade DDoS protection!${NC}"
}

# Main installation function
main() {
    show_banner
    
    log "Starting CloudNord Protection Advanced Installation..."
    
    check_root
    check_system
    update_system
    
    # Create installation directory
    mkdir -p "$INSTALL_DIR"
    
    install_python_deps
    create_service_user
    install_xdp_tools
    configure_ufw
    create_config_files
    create_management_scripts
    setup_monitoring
    create_web_directory
    create_systemd_service
    setup_log_rotation
    
    # Copy application files
    log "Installing application files..."
    cp proxy_server.py "$INSTALL_DIR/"
    cp firewall_manager.py "$INSTALL_DIR/"
    cp xdp_loader.py "$INSTALL_DIR/"
    cp ddos_detector.py "$INSTALL_DIR/"
    cp xdp_minecraft_protection.c "$INSTALL_DIR/"
    
    final_setup
}

# Run main function
main "$@"
