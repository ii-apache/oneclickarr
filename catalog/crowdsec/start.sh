#!/bin/sh
# Written by OneClickarr. Keeps the addresses CrowdSec found away from this computer.
# Your home network and Tailscale come first in the list, so they can never be blocked.
off() { nft delete table ip oneclickarr 2>/dev/null; nft delete table ip6 oneclickarr 2>/dev/null; }
off
nft -f - <<R
table ip oneclickarr {
  set bad { type ipv4_addr; flags timeout; }
  set home { type ipv4_addr; flags interval; elements = { 127.0.0.0/8, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16, 100.64.0.0/10 } }
  chain input { type filter hook input priority -10; policy accept; ip saddr @home accept; ip saddr @bad counter drop; }
  chain forward { type filter hook forward priority -10; policy accept; ip saddr @home accept; ip saddr @bad counter drop; }
}
R
[ $? = 0 ] || { echo "This computer does not let OneClickarr set up a firewall list."; sleep 60; exit 1; }
SIX=false
if [ -e /proc/net/if_inet6 ] && nft -f - <<R
table ip6 oneclickarr {
  set bad { type ipv6_addr; flags timeout; }
  set home { type ipv6_addr; flags interval; elements = { ::1/128, fc00::/7, fe80::/10 } }
  chain input { type filter hook input priority -10; policy accept; ip6 saddr @home accept; ip6 saddr @bad counter drop; }
  chain forward { type filter hook forward priority -10; policy accept; ip6 saddr @home accept; ip6 saddr @bad counter drop; }
}
R
then SIX=true; fi
sed "s/SIX/$SIX/" /guard/guard.yaml > /tmp/guard.yaml; chmod 600 /tmp/guard.yaml
crowdsec-firewall-bouncer -c /tmp/guard.yaml &
it=$!
trap 'kill $it; off; exit 0' TERM INT
wait $it
off
sleep 5
exit 1
