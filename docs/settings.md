# Settings reference

Every setting the app understands, with its default value and what it does.
You can leave any setting out - it keeps its default. To see the full file,
run:

```bash
python3 -m isc_config_studio example
```

Settings files are plain JSON, for example:

```json
{
  "domain": "home.lan",
  "lan_ip": "192.168.1.1",
  "lan_prefix": 24,
  "lan_interface": "eth0",
  "hosts": [{ "name": "printer", "ip": "192.168.1.20" }]
}
```

Use one with `generate --config my.json`. The window covers the main settings;
everything here can be set in the file.

## Network

| Setting | Default | Meaning |
|---|---|---|
| `domain` | `example.com` | The domain your server is responsible for (the "zone"). |
| `lan_ip` | `10.0.0.1` | Your server's address on the local network. It is also the DNS server and the default gateway unless you set those separately. |
| `lan_prefix` | `24` | The size of the local network in bits: `24` means `10.0.0.0/24` (about 250 devices). Must be 8, 16, 24 or 32 so the reverse zone can be derived. |
| `lan_interface` | `enp2s0` | The network card connected to the local network. See `ip link` for the names on your machine. |
| `wan_interface` | `enp1s0` | The network card connected to the internet. Reserved for the routing/NAT output; not written to any file yet. |
| `wan_ip` | `null` (none) | Optional public address. Reserved for the routing/NAT output. |

## BIND 9 (DNS)

| Setting | Default | Meaning |
|---|---|---|
| `bind_dir` | `/etc/bind` | Where BIND keeps its files. Zone file paths are written under it. Must be an absolute path without quotes, semicolons or `..`. |
| `bind_cache_dir` | `/var/cache/bind` | The `directory` option in `named.conf.options`: BIND's working directory. |
| `dns_mode` | `forwarder` | `forwarder` passes unknown names to the forwarders below; `recursive` resolves them from the root servers. |
| `forwarders` | `["1.1.1.1", "8.8.8.8"]` | Upstream DNS servers used in forwarder mode. |
| `listen_on` | `null` (none) | Addresses BIND listens on. Empty means `lan_ip`. |
| `trusted_networks` | `null` (none) | Networks allowed to query the server (the `trusted` ACL). Empty means `127.0.0.1` plus the local network. |
| `allow_transfer` | `null` (none) | Secondary servers allowed to copy your zones. Empty means no transfer allowed. |
| `nameservers` | `["ns1", "ns2"]` | Host labels for your name servers; they become `ns1.example.com`, `ns2.example.com`, and so on. |
| `nameserver_ips` | `null` (none) | One address per name server. Empty means `lan_ip` for each of them. |
| `apex_ip` | `null` (none) | The address of the bare domain name (`example.com`). Empty means `lan_ip`. |
| `soa_admin` | `admin` | The mailbox in the SOA record, as a label: `admin` means `admin@example.com`. |
| `hosts` | `[{"name": "www", "ip": "10.0.0.2"}]` | Extra name-to-address records, with their reverse entries. |
| `forward_soa` | see below | TTL and SOA timers for the forward zone. |
| `reverse_soa` | see below | TTL and SOA timers for the reverse zone. |

### `forward_soa` and `reverse_soa`

Both are objects with the same keys. `forward_soa` defaults to a TTL of
`604800`, `reverse_soa` to `86400`.

| Key | Default | Meaning |
|---|---|---|
| `ttl` | `604800` / `86400` | How long other servers may cache the records, in seconds. |
| `serial` | `1` | Version number of the zone. Bump it when you change the zone so secondaries reload it. |
| `refresh` | `86400` | How often a secondary checks for changes. |
| `retry` | `7200` | How long a secondary waits before retrying a failed check. Must be less than `refresh`. |
| `expire` | `604800` | When a secondary stops serving the zone if it cannot reach the master. Must be greater than `refresh` + `retry`. |
| `minimum` | `86400` | The negative-caching time (SOA minimum). |

All values are positive whole numbers and must fit in 32 bits.

## Kea DHCP

| Setting | Default | Meaning |
|---|---|---|
| `subnet_id` | `1` | Numeric id of the DHCP subnet. Kea requires it on every subnet. |
| `gateway_ip` | `null` (none) | Router address given to clients. Empty means `lan_ip`. |
| `dns_server_ip` | `null` (none) | DNS server given to clients. Empty means `lan_ip`. |
| `dhcp_pool_start` | `10.0.0.10` | First address handed out to clients. Must be inside the local network. |
| `dhcp_pool_end` | `10.0.0.100` | Last address handed out to clients. Must be inside the local network and after the start. |
| `lease_type` | `memfile` | How Kea stores leases. Only `memfile` is supported for now. |
| `lease_database` | `/var/lib/kea/kea-leases4.csv` | The lease file used by `memfile`. |
| `valid_lifetime` | `4000` | How long a client may keep a lease, in seconds. |
| `renew_timer` | `1000` | When clients start renewing. Must be less than `rebind_timer`. |
| `rebind_timer` | `2000` | When clients start rebinding. Must not be greater than `valid_lifetime`. |

## Derived values

Some values are computed instead of configured, so there is only one place to
change them:

- The **LAN network** (`10.0.0.0/24`) comes from `lan_ip` and `lan_prefix`.
- The **reverse zone** (`0.0.10.in-addr.arpa`) and the **zone file names**
  (`db.example.com`, `db.10.0.0`) come from the domain and the LAN network.

## Validation

`generate` refuses a settings file with problems, for example:

- a domain that is not a valid DNS name, or an address that is not a valid IPv4 address;
- a DHCP pool outside the LAN network, or a pool start after its end;
- a `lan_prefix` that is not a multiple of 8;
- SOA timers that do not make sense (`retry >= refresh`, `expire <= refresh + retry`);
- Kea timers out of order (`renew_timer >= rebind_timer` or `rebind_timer > valid_lifetime`);
- an unsafe `bind_dir` or `bind_cache_dir` (relative path, quotes, `;` or `..`).

The message tells you which setting to fix.
