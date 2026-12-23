# MANIFEST — Infrastructure Knowledge & Experience Transfer Package

- **Repository**: `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Target Branch**: `knowledge/teacher-infrastructure`
- **Root Path**: `knowledge/infrastructure/`
- **Target Architecture**: `Qwen4 + Strata + OpenCode Native + Google Harness²`
- **Package Status**: `READY_FOR_INDEPENDENT_QA` *(Teacher candidate package; no automatic Harness² Selection/Reflection claimed)*

---

## 1. Asset Counts Summary

| Category | Directory | Delivered Count | Integration Role |
| :--- | :--- | :---: | :--- |
| **Skills** | `skills/*/SKILL.md` | **`10`** | Native OpenCode on-demand investigation skills (`YAML frontmatter + hypothesis methodology`) |
| **Memory** | `memory/*.md` | **`3`** | `LongTermMEMORY.md` + durable protocol/kernel/architecture invariants (zero ephemeral host state) |
| **Candidate Experiences** | `experience/EXP-INFRA-*.md` | **`16`** *(+ `INDEX.md`)* | Real-world incident lessons (successes, tool timeouts, cache rollback, NO-GO capacity audit) |
| **Scripts & Tests** | `scripts/*` | **`7`** | Stdlib-only Python 3.10+ & Bash diagnostic/safety tools + `7/7 PASS` unit test suite |
| **References** | `references/*.md` | **`3`** | RFC/man-page standards, version compatibility matrix, test evidence & read-only command quickref |
| **Governance** | `MANIFEST.md`, `HANDOVER_REPORT.md` | **`2`** | Complete SHA-256 inventory, source audit scope, and DLP security verification |

---

## 2. Complete File Inventory & SHA-256 Checksums

| Relative Path (`knowledge/infrastructure/...`) | Category | Size (Bytes) | SHA-256 |
| :--- | :---: | ---: | :--- |
| `experience/EXP-INFRA-01_nginx_maintenance_query_and_webview_referer.md` | `experience` | `5236` | `eaada1307e4f15fbebfe2eeb8c46cfabb95133f2a1a7c920e4841f9e02bbf21f` |
| `experience/EXP-INFRA-02_intermittent_502_chunked_gzip_framing.md` | `experience` | `4613` | `ec41f5b032c3ae1f37a9c4faa6507ee263169ed6e56678b320023671d0380894` |
| `experience/EXP-INFRA-03_docker_proxy_bluegreen_and_antivirus_false_block.md` | `experience` | `5747` | `ed951f152070520ae13e5e85c574ab05077c9a1cdf4c4ceecf4fc2c0c717aa5f` |
| `experience/EXP-INFRA-04_sso_oidc_hairpin_nat_sni_and_zalo_444.md` | `experience` | `5314` | `9db81816eaf45e96b38262a0be6c2352c10cc80fcb66aea6e0a1878405caa218` |
| `experience/EXP-INFRA-05_haproxy_timers_and_19m_spa_n_plus_1_fanout.md` | `experience` | `5615` | `465b45703563dd39de4f28f5a563e021ceabd87800c540a68b7a4e87f6979dcd` |
| `experience/EXP-INFRA-06_ubuntu_root_enospc_deleted_fd_and_ext4_reserve.md` | `experience` | `4798` | `7f0c29c855171fafb2c130aee596bb78d4ac8f2ca9e34f8f052bf06f1045b37a` |
| `experience/EXP-INFRA-07_centos_cotenant_docker_pg5432_and_hidden_dnat.md` | `experience` | `4826` | `b3044463068c466f4cd8fd96dc3a791e7953fa6d4e3d778bc69d7f2a658219d1` |
| `experience/EXP-INFRA-08_ephemeral_port_exhaustion_and_dns_5s_stall.md` | `experience` | `5652` | `2d0472c0ab13b478f2b527e9e0e6b4d07d49f19d688a9dfddc3a9a4f599f8791` |
| `experience/EXP-INFRA-09_log_glob_pipetimeout_and_haproxy_2s_check_trap.md` | `experience` | `4571` | `0e46fb37e2d3373d058ee1956a9444c550e50c890164277ea47873971151ffbb` |
| `experience/EXP-INFRA-10_http2_421_misdirected_request_wildcard_coalescing.md` | `experience` | `4731` | `026901733c49df8ed59048f127cf220aebe365b51e9196ae157a5f683527b4b9` |
| `experience/EXP-INFRA-11_nginx_zombie_shutting_down_workers_and_tls_storm.md` | `experience` | `4617` | `851712029ffc8f77317b59b02a8c150dc5cb5ccfc843cc974b5b067813fd64c6` |
| `experience/EXP-INFRA-12_remote_clear_site_data_cache_backfire_and_rollback.md` | `experience` | `5557` | `2656c02efa363a58d76a441327d0bc5c9023720092dec911c8c627001f75bb87` |
| `experience/EXP-INFRA-13_staged_double_proxy_cutover_and_cpu_affinity.md` | `experience` | `5191` | `62379c3605046f904e35dcc18110aa7735928e363140370dccb5396efefdf43e` |
| `experience/EXP-INFRA-14_batch_pdf_haproxy_sidecar_and_logrotate_su_trap.md` | `experience` | `5306` | `40f5411f5661e89a86fbfa16bc5ab35f63b89a24931663561c843b41accaeffc` |
| `experience/EXP-INFRA-15_edge_ntp_clock_drift_and_flock_fd_inheritance.md` | `experience` | `5276` | `2e856d88a92f69c598b01b95fc836881e4277293a6fbe64790e00f8d5f4f7310` |
| `experience/EXP-INFRA-16_stateful_gateway_capacity_and_scope_guardrails.md` | `experience` | `6091` | `e1633ce383183cba7b7ec06419f5001aafbea06a1ab97a1c08866ff749b05737` |
| `experience/INDEX.md` | `experience` | `5608` | `d524b7e6ab7bae7aada574003b3d4ca3e9f636db3656cbee00c8793cfb7107fa` |
| `HANDOVER_REPORT.md` | `governance` | `14244` | `d11d967421938bbe7156200cc4ee21fe9fab99248d10cfdd8b332de937510b6e` |
| `memory/ARCHITECTURE_AND_SAFETY_CONVENTIONS.md` | `memory` | `7281` | `8c5430dc0b36fae3fe6f679155970ad3aeae249f3aa2c4b178a448f0923312ae` |
| `memory/LongTermMEMORY.md` | `memory` | `7449` | `6ac4b97615652e6867fa09c51d2c8ad5a6b2c8d7b43616ecf93fcf2cbf8303c9` |
| `memory/PROTOCOL_AND_KERNEL_INVARIANTS.md` | `memory` | `7603` | `7174cc6e398a5b753bb9e4c0cece71203e7c2e757d7aaaedd881b5850d218010` |
| `references/DIAGNOSTIC_COMMAND_QUICKREF.md` | `references` | `4494` | `c5111ef1ca2656202a7be38a4d3580a899f7478021ee8e37d216c68f9fb77830` |
| `references/OFFICIAL_STANDARDS_AND_DOCS.md` | `references` | `5995` | `d7dd0d8592e1721f0041ed39cb15082b1ed92ec18f3c5fe7664f8a17899c2d89` |
| `references/SCRIPT_COMPATIBILITY_AND_TEST_EVIDENCE.md` | `references` | `8105` | `406a394230fb48ae53c7e6723ff02071eac93d27eba84ac30aba331b0f0de379` |
| `scripts/docker_bluegreen_parity_checker.py` | `scripts` | `6142` | `5c7c14c9eda6e2f43bbfbf65353c94fa5c90c40dccbb67ad1e7c10754080f9b1` |
| `scripts/flock_safe_cron_wrapper.sh` | `scripts` | `1690` | `ff5b0b4a87a60807a9b776b1073636a64c40f21cfa4959298bcdc0f81df0922e` |
| `scripts/haproxy_nginx_log_forensics.py` | `scripts` | `11885` | `ab7e4d6b0b9eb9200030919f0014c069610a222367543d43f840dab332acc60b` |
| `scripts/http11_chunked_gzip_inspector.py` | `scripts` | `6990` | `0f64284271139003a6139ff85de5e695216fed0bf03433c3013daf59c737db5d` |
| `scripts/linux_storage_and_port_auditor.py` | `scripts` | `7176` | `c51b1b850db3443ab02faa3b5e6db185c2ace30fa33538ef7835d928bb82dd3a` |
| `scripts/safe_scanner_blocklist_and_dlp.py` | `scripts` | `9852` | `b21191f3b78acce0581a08271e609ec6047d2d4bd9f49a9dffd1d703c819be11` |
| `scripts/test_all_scripts.py` | `scripts` | `10542` | `46938ce4424c9f6517f531c5a15183d0771d7158fc174437fe31fe77d5b68735` |
| `skills/docker-bluegreen-and-cotenant-safety/SKILL.md` | `skills` | `7316` | `9c56c8477bfa8797d5afcd72c540111963b977e9a3965d15751fb111e80d84d1` |
| `skills/edge-security-scanner-and-dlp-governance/SKILL.md` | `skills` | `6309` | `f48f3a26dc27ad19b06d1ad2c8a87a9173309a997b1e4232a7868cef95ba116f` |
| `skills/ha-failover-and-double-proxy-migration/SKILL.md` | `skills` | `7176` | `d50c04e4abf56012056842489eedd9f3740dbddb33e4d1be9605de831c326162` |
| `skills/haproxy-load-balancing-and-timers/SKILL.md` | `skills` | `7348` | `3dffa1e6218266b71cf943d57a1f2f573da9df4e809ce7d75eb76ede7f60aa46` |
| `skills/linux-kernel-tcp-cpu-and-capacity/SKILL.md` | `skills` | `7422` | `2b4992c40dcc4dd21ceb720f5902cdea915046c691cddfba354ba0e50ff3c938` |
| `skills/linux-storage-vfs-and-systemd/SKILL.md` | `skills` | `7210` | `245ab978e906b2c66a65dbf173040a625299cbd4007519289606dbba0c29275c` |
| `skills/nginx-reverse-proxy-diagnostics/SKILL.md` | `skills` | `8318` | `fa51c2a4a226bda21c1988823ead8b7e1b2cd68248d7c004dd3c046096e99fec` |
| `skills/observability-burst-and-reconciliation/SKILL.md` | `skills` | `7187` | `eeb6af10cf834c1ba4efb482ba23286935d5c35d612535bec88dfa3babce60bf` |
| `skills/operational-change-and-scope-guardrails/SKILL.md` | `skills` | `6656` | `7eb4bae5db3c4cd1faa9531f4dcc7e208e2c73ec03a61f57432b5c0643254013` |
| `skills/tls-dns-oauth-network-chain/SKILL.md` | `skills` | `7289` | `fddf0d182d7e0323a3d9d9e276ef484f626a19a974257eb7ea3396bd905cf2f8` |
