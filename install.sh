#!/bin/bash

# CloudNord Protection - Minecraft DDoS Protection Installation Script
# This script installs and configures the complete protection system

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
INSTALL_DIR="/opt/cloudnord-protection"
SERVICE_USER="cloudnord"
PYTHON_VERSION="3.8"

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
    
    # Check available memory
    MEMORY_GB=$(free -g | awk '/^Mem:/{print $2}')
    if [[ $MEMORY_GB -lt 1 ]]; then
        warning "System has less than 1GB RAM. Performance may be affected."
    fi
    
    # Check disk space
    DISK_SPACE=$(df / | awk 'NR==2{print $4}')
    if [[ $DISK_SPACE -lt 1048576 ]]; then  # 1GB in KB
        warning "Less than 1GB disk space available. Installation may fail."
    fi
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
        lsb-release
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
        asyncio \
        struct \
        json \
        time \
        logging \
        subprocess \
        threading \
        typing \
        ipaddress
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

# Install XDP tools
install_xdp_tools() {
    log "Installing XDP development tools..."
    
    # Install kernel headers
    apt-get install -y linux-headers-$(uname -r)
    
    # Install LLVM and Clang for XDP compilation
    apt-get install -y llvm clang
    
    # Install libbpf development libraries
    apt-get install -y libbpf-dev
    
    # Install iproute2 (for ip command)
    apt-get install -y iproute2
    
    info "XDP tools installed successfully"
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
    
    info "UFW firewall configured and enabled"
}

# Create systemd service
create_systemd_service() {
    log "Creating systemd service..."
    
    cat > /etc/systemd/system/cloudnord-protection.service << EOF
[Unit]
Description=CloudNord Protection - Minecraft DDoS Protection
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
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW

[Install]
WantedBy=multi-user.target
EOF

    # Reload systemd and enable service
    systemctl daemon-reload
    systemctl enable cloudnord-protection.service
    
    info "Systemd service created and enabled"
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

    info "Log rotation configured"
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

    # Set proper permissions
    chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
    chmod 600 "$INSTALL_DIR"/*.json
    
    info "Configuration files created"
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
echo "Active Connections:"
netstat -tn | grep ESTABLISHED | wc -l
EOF

    # Restart script
    cat > "$INSTALL_DIR/restart.sh" << 'EOF'
#!/bin/bash
echo "Restarting CloudNord Protection..."
systemctl restart cloudnord-protection.service
systemctl status cloudnord-protection.service
EOF

    # Make scripts executable
    chmod +x "$INSTALL_DIR"/*.sh
    chown "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"/*.sh
    
    info "Management scripts created"
}

# Setup monitoring
setup_monitoring() {
    log "Setting up monitoring..."
    
    # Create monitoring script
    cat > "$INSTALL_DIR/monitor.sh" << 'EOF'
#!/bin/bash

# CloudNord Protection Monitoring Script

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
EOF

    chmod +x "$INSTALL_DIR/monitor.sh"
    
    # Add to crontab
    (crontab -l 2>/dev/null; echo "*/5 * * * * $INSTALL_DIR/monitor.sh") | crontab -
    
    info "Monitoring setup completed"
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
    
    info "Web directory created"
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
        log "CloudNord Protection service started successfully!"
    else
        error "Failed to start CloudNord Protection service"
    fi
    
    # Show status
    info "Service Status:"
    systemctl status cloudnord-protection.service --no-pager
    
    # Show firewall status
    info "Firewall Status:"
    ufw status
    
    # Show access information
    log "Installation completed successfully!"
    echo ""
    echo -e "${GREEN}=== CloudNord Protection Installation Complete ===${NC}"
    echo ""
    echo -e "${BLUE}Web Interface:${NC} http://$(hostname -I | awk '{print $1}'):8080"
    echo -e "${BLUE}Service Status:${NC} systemctl status cloudnord-protection"
    echo -e "${BLUE}Service Logs:${NC} journalctl -u cloudnord-protection -f"
    echo -e "${BLUE}Management Scripts:${NC} $INSTALL_DIR/"
    echo ""
    echo -e "${YELLOW}Next Steps:${NC}"
    echo "1. Open the web interface to add your Minecraft servers"
    echo "2. Configure your Minecraft clients to connect to the proxy IP and ports"
    echo "3. Monitor the protection status through the web interface"
    echo ""
    echo -e "${GREEN}Your Minecraft servers are now protected!${NC}"
}

# Main installation function
main() {
    log "Starting CloudNord Protection installation..."
    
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
    
    final_setup
}

# Run main function
main "$@"
