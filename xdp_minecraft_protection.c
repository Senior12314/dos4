/*
 * CloudNord Protection - Advanced eBPF XDP Program for Minecraft DDoS Protection
 * 
 * This eBPF XDP program provides kernel-level DDoS protection specifically
 * designed for Minecraft servers with advanced packet filtering, rate limiting,
 * and attack detection.
 */

#include <linux/bpf.h>
#include <linux/if_ether.h>
#include <linux/ip.h>
#include <linux/tcp.h>
#include <linux/udp.h>
#include <linux/in.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_endian.h>

// XDP return codes
#define XDP_ABORTED 0
#define XDP_DROP 1
#define XDP_PASS 2
#define XDP_TX 3
#define XDP_REDIRECT 4

// Protection thresholds
#define MAX_CONNECTIONS_PER_IP 10
#define MAX_PACKETS_PER_SECOND 1000
#define MAX_SYN_RATE 50
#define BLOCK_DURATION_SECONDS 300
#define WHITELIST_SIZE 1000
#define BLACKLIST_SIZE 10000

// Connection tracking structure
struct connection_info {
    __u32 last_seen;
    __u32 packet_count;
    __u32 connection_count;
    __u32 syn_count;
    __u8 is_blocked;
    __u8 is_whitelisted;
    __u8 attack_type;
    __u8 reserved;
};

// Attack detection structure
struct attack_stats {
    __u32 total_packets;
    __u32 dropped_packets;
    __u32 blocked_ips;
    __u32 syn_floods_detected;
    __u32 udp_floods_detected;
    __u32 connection_floods_detected;
};

// BPF Maps for tracking and protection
struct {
    __uint(type, BPF_MAP_TYPE_LRU_HASH);
    __uint(max_entries, 100000);
    __type(key, __u32);  // IP address
    __type(value, struct connection_info);
} connection_tracker SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, WHITELIST_SIZE);
    __type(key, __u32);  // IP address
    __type(value, __u8); // 1 if whitelisted
} whitelist SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, BLACKLIST_SIZE);
    __type(key, __u32);  // IP address
    __type(value, __u32); // block timestamp
} blacklist SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, __u32);
    __type(value, struct attack_stats);
} attack_stats_map SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, __u32);
    __type(value, __u32); // current time
} time_map SEC(".maps");

// Minecraft server ports (common ports)
static const __u16 minecraft_ports[] = {
    25565, 25566, 25567, 25568, 25569, 25570,
    25571, 25572, 25573, 25574, 25575
};

// Helper function to get current time
static __always_inline __u32 get_current_time() {
    __u32 key = 0;
    __u32 *time_ptr = bpf_map_lookup_elem(&time_map, &key);
    if (time_ptr) {
        return *time_ptr;
    }
    return 0;
}

// Helper function to check if port is Minecraft port
static __always_inline int is_minecraft_port(__u16 port) {
    for (int i = 0; i < sizeof(minecraft_ports) / sizeof(minecraft_ports[0]); i++) {
        if (port == minecraft_ports[i]) {
            return 1;
        }
    }
    return 0;
}

// Helper function to check if IP is whitelisted
static __always_inline int is_whitelisted(__u32 ip) {
    __u8 *whitelisted = bpf_map_lookup_elem(&whitelist, &ip);
    return whitelisted && *whitelisted == 1;
}

// Helper function to check if IP is blacklisted
static __always_inline int is_blacklisted(__u32 ip) {
    __u32 *block_time = bpf_map_lookup_elem(&blacklist, &ip);
    if (!block_time) {
        return 0;
    }
    
    __u32 current_time = get_current_time();
    if (current_time - *block_time > BLOCK_DURATION_SECONDS) {
        // Remove expired blacklist entry
        bpf_map_delete_elem(&blacklist, &ip);
        return 0;
    }
    
    return 1;
}

// Helper function to update attack statistics
static __always_inline void update_attack_stats(__u32 attack_type) {
    __u32 key = 0;
    struct attack_stats *stats = bpf_map_lookup_elem(&attack_stats_map, &key);
    if (!stats) {
        return;
    }
    
    stats->total_packets++;
    
    switch (attack_type) {
        case 1: // SYN flood
            stats->syn_floods_detected++;
            break;
        case 2: // UDP flood
            stats->udp_floods_detected++;
            break;
        case 3: // Connection flood
            stats->connection_floods_detected++;
            break;
        default:
            stats->dropped_packets++;
            break;
    }
}

// Helper function to block IP
static __always_inline void block_ip(__u32 ip) {
    __u32 current_time = get_current_time();
    bpf_map_update_elem(&blacklist, &ip, &current_time, BPF_ANY);
    
    // Update attack stats
    __u32 key = 0;
    struct attack_stats *stats = bpf_map_lookup_elem(&attack_stats_map, &key);
    if (stats) {
        stats->blocked_ips++;
    }
}

// Main XDP program
SEC("xdp")
int xdp_minecraft_protection(struct xdp_md *ctx) {
    void *data_end = (void *)(long)ctx->data_end;
    void *data = (void *)(long)ctx->data;
    
    // Parse Ethernet header
    struct ethhdr *eth = data;
    if ((void *)eth + sizeof(*eth) > data_end) {
        return XDP_ABORTED;
    }
    
    // Only process IPv4 packets
    if (eth->h_proto != bpf_htons(ETH_P_IP)) {
        return XDP_PASS;
    }
    
    // Parse IP header
    struct iphdr *iph = (struct iphdr *)(eth + 1);
    if ((void *)iph + sizeof(*iph) > data_end) {
        return XDP_ABORTED;
    }
    
    // Only process TCP and UDP packets
    if (iph->protocol != IPPROTO_TCP && iph->protocol != IPPROTO_UDP) {
        return XDP_PASS;
    }
    
    __u32 src_ip = iph->saddr;
    __u32 dst_ip = iph->daddr;
    
    // Check if source IP is whitelisted
    if (is_whitelisted(src_ip)) {
        return XDP_PASS;
    }
    
    // Check if source IP is blacklisted
    if (is_blacklisted(src_ip)) {
        update_attack_stats(0); // Generic drop
        return XDP_DROP;
    }
    
    // Get current time
    __u32 current_time = get_current_time();
    
    // Update time map
    __u32 time_key = 0;
    bpf_map_update_elem(&time_map, &time_key, &current_time, BPF_ANY);
    
    // Get or create connection info for this IP
    struct connection_info *conn_info = bpf_map_lookup_elem(&connection_tracker, &src_ip);
    struct connection_info new_conn = {0};
    
    if (!conn_info) {
        new_conn.last_seen = current_time;
        new_conn.packet_count = 1;
        new_conn.connection_count = 0;
        new_conn.syn_count = 0;
        new_conn.is_blocked = 0;
        new_conn.is_whitelisted = 0;
        new_conn.attack_type = 0;
        conn_info = &new_conn;
    } else {
        // Update existing connection info
        conn_info->packet_count++;
        conn_info->last_seen = current_time;
    }
    
    // Process TCP packets
    if (iph->protocol == IPPROTO_TCP) {
        struct tcphdr *tcp = (struct tcphdr *)(iph + 1);
        if ((void *)tcp + sizeof(*tcp) > data_end) {
            return XDP_ABORTED;
        }
        
        __u16 dst_port = bpf_ntohs(tcp->dest);
        
        // Only process Minecraft ports
        if (!is_minecraft_port(dst_port)) {
            return XDP_PASS;
        }
        
        // Check for SYN flood attack
        if (tcp->syn && !tcp->ack) {
            conn_info->syn_count++;
            
            // Detect SYN flood
            if (conn_info->syn_count > MAX_SYN_RATE) {
                block_ip(src_ip);
                update_attack_stats(1); // SYN flood
                return XDP_DROP;
            }
        }
        
        // Check for connection flood
        if (tcp->syn && tcp->ack) {
            conn_info->connection_count++;
            
            if (conn_info->connection_count > MAX_CONNECTIONS_PER_IP) {
                block_ip(src_ip);
                update_attack_stats(3); // Connection flood
                return XDP_DROP;
            }
        }
    }
    
    // Process UDP packets
    if (iph->protocol == IPPROTO_UDP) {
        struct udphdr *udp = (struct udphdr *)(iph + 1);
        if ((void *)udp + sizeof(*udp) > data_end) {
            return XDP_ABORTED;
        }
        
        __u16 dst_port = bpf_ntohs(udp->dest);
        
        // Only process Minecraft ports
        if (!is_minecraft_port(dst_port)) {
            return XDP_PASS;
        }
        
        // Check for UDP flood
        if (conn_info->packet_count > MAX_PACKETS_PER_SECOND) {
            block_ip(src_ip);
            update_attack_stats(2); // UDP flood
            return XDP_DROP;
        }
    }
    
    // Update connection tracker
    bpf_map_update_elem(&connection_tracker, &src_ip, conn_info, BPF_ANY);
    
    // Check for general packet flood
    if (conn_info->packet_count > MAX_PACKETS_PER_SECOND) {
        block_ip(src_ip);
        update_attack_stats(0); // Generic flood
        return XDP_DROP;
    }
    
    return XDP_PASS;
}

// License
char _license[] SEC("license") = "GPL";
