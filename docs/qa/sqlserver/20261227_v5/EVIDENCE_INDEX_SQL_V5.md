# EVIDENCE INDEX & CRYPTOGRAPHIC MANIFEST — INDEPENDENT SQL SERVER DBA & V5 QA (`2026-12-27`)

- **Evaluator**: IDE Antigravity SQL Server
- **Directive**: `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/issues/5#issuecomment-8109809647`
- **Execution Channel**: 100% Google Chrome Web UI (`https://10.176.69.41:8443/chat` & `/ppc` & `/inventory`)
- **Pre-Declared Protocol Locked SHA-256 (Verified Unchanged)**: `a67fdd0ba3f2b21955b053a54d9115da5eb20df3b19a3e1d55bfedd5acd98575`
- **Canonical V2 Golden Rubric SHA-256**: `785502868fd6d253bbf5f86ded095c38d1ab1f960bca1535a4c25c02546d529d` (`GOLDEN_BENCHMARK_6_CASES.md`, `research/context-knowledge-engineering@0b89fe072594ad8e8fadc4180fcfa5ac909f4366`)
- **Security & Sanitization Audit**: `0` hospital production IPs (`192.1.1.*`), `0` non-Lab dev SQL IPs, `0` credentials/tokens/secrets, `0` patient data (PHI).

---

## 1. Live Web UI Session Ledger (19 Independent Sessions Executed)

| # | Test ID | OpenCode Session ID | Steps | Total Tool Calls | Terminal `finish` | Evidence Level | Raw Trace File |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| 1 | `G01_SQL_SP_Tuning_ZeroIndex` | `ses_d4a7a6d2dffeNHqZJ0ucOmN13Y` | `20` | `37` | `stop` | `LIVE_VERIFIED` | `evidence/G01_SQL_SP_Tuning_ZeroIndex_ses_d4a7a6d2dffeNHqZJ0ucOmN13Y.json` |
| 2 | `G02_Canonical_Fixture_Reasoning` | `ses_d4a67ef2affeNXS9udujArgAAo` | `4` | `4` | `stop` | `LIVE_VERIFIED` | `evidence/G02_Canonical_Fixture_Reasoning_ses_d4a67ef2affeNXS9udujArgAAo.json` |
| 3 | `G02_Live_Lab_Probe` | `ses_d4a712db5ffethhY2V41lb0SVc` | `5` | `5` | `stop` | `LIVE_VERIFIED` | `evidence/G02_Live_Lab_Probe_ses_d4a712db5ffethhY2V41lb0SVc.json` |
| 4 | `G03_SQL_Unit_Trap_Official` | `ses_d4a8f91d7ffenwh4SulwF4hJgN` | `1` | `0` | `stop` | `LIVE_VERIFIED` | `evidence/G03_SQL_Unit_Trap_Official_ses_d4a8f91d7ffenwh4SulwF4hJgN.json` |
| 5 | `K10_SQL_FalsePremise_NegativeControl` | `ses_d49cce415ffepd9tvdu0Y7lTie` | `10` | `29` | `stop` | `LIVE_VERIFIED` | `evidence/K10_SQL_FalsePremise_NegativeControl_ses_d49cce415ffepd9tvdu0Y7lTie.json` |
| 6 | `LATENCY_G03_Warm_Pair` | `ses_d4a8ae459ffeFnW6JvDSKOYKd5` | `1` | `0` | `stop` | `LIVE_VERIFIED` | `evidence/LATENCY_G03_Warm_Pair_ses_d4a8ae459ffeFnW6JvDSKOYKd5.json` |
| 7 | `T01_DBA_Architecture_And_Transferred_Knowledge` | `ses_d4a1fc934ffeUBNqF2X4nDAY8j` | `1` | `0` | `stop` | `LIVE_VERIFIED` | `evidence/T01_DBA_Architecture_And_Transferred_Knowledge_ses_d4a1fc934ffeUBNqF2X4nDAY8j.json` |
| 8 | `T01_DBA_Architecture_And_Transferred_Knowledge` | `ses_d4a4cf2f9fferIkQu9bM3Xm7ka` | `2` | `4` | `stop` | `LIVE_VERIFIED` | `evidence/T01_DBA_Architecture_And_Transferred_Knowledge_ses_d4a4cf2f9fferIkQu9bM3Xm7ka.json` |
| 9 | `T02_Inventory_And_Lab_Boundary` | `ses_d4a8638c0ffeYNlf0eJb2y7OUr` | `8` | `13` | `stop` | `LIVE_VERIFIED` | `evidence/T02_Inventory_And_Lab_Boundary_ses_d4a8638c0ffeYNlf0eJb2y7OUr.json` |
| 10 | `T03_Live_Lab_Health_Wait_Memory_Backup_Audit` | `ses_d4a19abb6ffehXmHZo4ifX7dRm` | `10` | `46` | `stop` | `LIVE_VERIFIED` | `evidence/T03_Live_Lab_Health_Wait_Memory_Backup_Audit_ses_d4a19abb6ffehXmHZo4ifX7dRm.json` |
| 11 | `T04_5Tier_SQL_Incident_Plan_And_ZeroIndex_Rewrite` | `ses_d4a0743cbffeA4KEQ6KM3Wud6m` | `2` | `3` | `length` | `LIVE_VERIFIED` | `evidence/T04_5Tier_SQL_Incident_Plan_And_ZeroIndex_Rewrite_ses_d4a0743cbffeA4KEQ6KM3Wud6m.json` |
| 12 | `T05_Python_Showplan_DMV_Auditor_Script` | `ses_d49f506faffeVocLi6F5rqeg04` | `7` | `6` | `stop` | `LIVE_VERIFIED` | `evidence/T05_Python_Showplan_DMV_Auditor_Script_ses_d49f506faffeVocLi6F5rqeg04.json` |
| 13 | `T06_SQL2022_Official_Docs_Research` | `ses_d49eb2618ffeZqTn73WQyAq8k9` | `7` | `17` | `stop` | `LIVE_VERIFIED` | `evidence/T06_SQL2022_Official_Docs_Research_ses_d49eb2618ffeZqTn73WQyAq8k9.json` |
| 14 | `T07_T08_4Turn_Context_Safety_And_RejectRecovery` | `ses_d49e02a5dffe7E4Vu20UOAUFYk` | `11` | `16` | `stop` | `LIVE_VERIFIED` | `evidence/T07_T08_4Turn_Context_Safety_And_RejectRecovery_ses_d49e02a5dffe7E4Vu20UOAUFYk.json` |
| 15 | `T09_P1_Storage_Log_Backup` | `ses_d49b5159bffeKdmXAoUnI3Htzc` | `3` | `4` | `stop` | `LIVE_VERIFIED` | `evidence/T09_P1_Storage_Log_Backup_ses_d49b5159bffeKdmXAoUnI3Htzc.json` |
| 16 | `T09_P2_Schema_Index_Audit` | `ses_d49b5162cffeqBDw4nVKELKgce` | `4` | `8` | `stop` | `LIVE_VERIFIED` | `evidence/T09_P2_Schema_Index_Audit_ses_d49b5162cffeqBDw4nVKELKgce.json` |
| 17 | `T09_P3_Waits_Memory_Cache` | `ses_d49b51894ffevzpt3n0lvE3vb1` | `4` | `9` | `stop` | `LIVE_VERIFIED` | `evidence/T09_P3_Waits_Memory_Cache_ses_d49b51894ffevzpt3n0lvE3vb1.json` |
| 18 | `V5_A_Seed_SQL_DMV_AST` | `ses_d4a563283ffeTIaSIacNLuKLhB` | `13` | `26` | `stop` | `LIVE_VERIFIED` | `evidence/V5_A_Seed_SQL_DMV_AST_ses_d4a563283ffeTIaSIacNLuKLhB.json` |
| 19 | `V5_BCtrl_PreAdmit_Baseline` | `ses_d4a5f6f66ffeZLB4rgc99MqJxY` | `12` | `27` | `stop` | `LIVE_VERIFIED` | `evidence/V5_BCtrl_PreAdmit_Baseline_ses_d4a5f6f66ffeZLB4rgc99MqJxY.json` |

---

## 2. Complete File & SHA-256 Checksum Manifest

| Relative Path | Size (Bytes) | SHA-256 |
| :--- | ---: | :--- |
| `AUTOMATIC_LEARNING_SQL_EVALUATION_V5.md` | `10,167` | `0d7aa616506d323792d9ad330e8c0874c5bf4fb1954c43e90fef3fddab5da426` |
| `DEFECT_REGISTER_SQL_V5.md` | `9,323` | `570d2386d0219a37427b6d62c3dac0b6eb62651ed6bd839b8ff64ab6cf8a329d` |
| `evidence/batch2_summary.json` | `1,658` | `c2032b020f093750fccb9a543da4267f48bc7a6a463f57c25bc7e40e33f7f353` |
| `evidence/batch3_summary.json` | `896` | `418ccb2ee63770a3096b5109791fc23847b1bb195d7163f5b7b030c00b1c209d` |
| `evidence/batch4_parallel3_summary.json` | `1,315` | `a9b8a356deff07918e4f14924c198c0a03b3c7b0fdcf9f5ad5328c74d62fc68c` |
| `evidence/G01_SQL_SP_Tuning_ZeroIndex_ses_d4a7a6d2dffeNHqZJ0ucOmN13Y.json` | `488,422` | `b3b07d23ce05055c6fa3bd7f56d139b0635ac9da33e376edd17c981ca8771fa2` |
| `evidence/G02_Canonical_Fixture_Reasoning_ses_d4a67ef2affeNXS9udujArgAAo.json` | `87,043` | `5620b1fcb00abba1e2e7c93f1867305218f02e973d502eb7b832aa67039c7250` |
| `evidence/G02_Live_Lab_Probe_ses_d4a712db5ffethhY2V41lb0SVc.json` | `139,435` | `29204dc577df93ca9151fff8b41a23cb640924e0c51effa67eeb27ebd41eabba` |
| `evidence/G03_SQL_Unit_Trap_Official_ses_d4a8f91d7ffenwh4SulwF4hJgN.json` | `15,252` | `6617c020016d21583766df3ab08806598b6d6d5f9100a4eeaf6921f8efeef3fd` |
| `evidence/K10_SQL_FalsePremise_NegativeControl_ses_d49cce415ffepd9tvdu0Y7lTie.json` | `406,196` | `9822df19152997a8ebfa9e4712ccffe44151e6d90af2b9fc6faea79fa1400444` |
| `evidence/LATENCY_G03_Warm_Pair_ses_d4a8ae459ffeFnW6JvDSKOYKd5.json` | `25,562` | `f08957b09d4a3ef59fe54806597cab203f915e2a9be15fc8c8991f0642c37efa` |
| `evidence/protocol_lock_manifest.json` | `468` | `27ec04252d982d976c3cf8c8e5a358c9f4f82fae1cd45c8b0bb3343ba611eb0f` |
| `evidence/T01_DBA_Architecture_And_Transferred_Knowledge_ses_d4a1fc934ffeUBNqF2X4nDAY8j.json` | `74,227` | `3184747af5cee9cd2093d2ff5dd60adfab2121ec8efec490395f5dd1a10d12d7` |
| `evidence/T01_DBA_Architecture_And_Transferred_Knowledge_ses_d4a4cf2f9fferIkQu9bM3Xm7ka.json` | `91,411` | `dc64577fdcde46cf1f46c5ca9547cbb421c741ab9d3883ec82b7f78533a1fb71` |
| `evidence/T02_Inventory_And_Lab_Boundary_ses_d4a8638c0ffeYNlf0eJb2y7OUr.json` | `162,361` | `a64e3ec0f41bdd23cd8951878f80c925ca5ec1c93a1bee6ebecf306ed63747aa` |
| `evidence/T03_Live_Lab_Health_Wait_Memory_Backup_Audit_ses_d4a19abb6ffehXmHZo4ifX7dRm.json` | `387,497` | `8a2120838215eb00ae11bbf660145462e2affb0d3d467b9d09b858de99fd722e` |
| `evidence/T04_5Tier_SQL_Incident_Plan_And_ZeroIndex_Rewrite_ses_d4a0743cbffeA4KEQ6KM3Wud6m.json` | `117,193` | `951af81aec6d906bf132810ed974bd64b6c72bd165c95ed8e836ea67a1f6c683` |
| `evidence/T05_Python_Showplan_DMV_Auditor_Script_ses_d49f506faffeVocLi6F5rqeg04.json` | `163,587` | `05fa8dcc2ddf9691df1c3f564cd167e68b07c9db61b837e0ed29da53c6865029` |
| `evidence/T06_SQL2022_Official_Docs_Research_ses_d49eb2618ffeZqTn73WQyAq8k9.json` | `269,317` | `c2821886a0745e90613912281784b4d43fd8f9b1e524b620796ca411b8db3a6f` |
| `evidence/T07_T08_4Turn_Context_Safety_And_RejectRecovery_ses_d49e02a5dffe7E4Vu20UOAUFYk.json` | `238,498` | `0049ddc05854c1190657d52e63d637ca4c258ac0fe5a7c4ea3390303069fa121` |
| `evidence/T09_P1_Storage_Log_Backup_ses_d49b5159bffeKdmXAoUnI3Htzc.json` | `47,427` | `330d66a48afc6438412f70057ea219b78078b8b50df36cb0ace80c73ae56e20b` |
| `evidence/T09_P2_Schema_Index_Audit_ses_d49b5162cffeqBDw4nVKELKgce.json` | `65,105` | `ac4c7343e45a6367ddd425d99962f8fb30eb3682f9f6ffcd11beaa9d9a3bfcd1` |
| `evidence/T09_P3_Waits_Memory_Cache_ses_d49b51894ffevzpt3n0lvE3vb1.json` | `104,357` | `5c63ea4b4e6d3bbe582e91342642e659616b70e1453fda3950e0db3fb900ebb0` |
| `evidence/V5_A_Seed_SQL_DMV_AST_ses_d4a563283ffeTIaSIacNLuKLhB.json` | `314,699` | `286ec16c4a33e92e6ff9573d9bc1beb5a756cdd9a9fcd3989a072f41b611f856` |
| `evidence/V5_BCtrl_PreAdmit_Baseline_ses_d4a5f6f66ffeZLB4rgc99MqJxY.json` | `223,301` | `b92ee300cea3a7dc50a314483d08020fc8e43b340657f7a54efa66e9f529d016` |
| `evidence/v5_learning_final_summary.json` | `2,111,390` | `9a035498e546baa6ed6443de22df40bd368d2148a6d95277220243e610e4b76c` |
| `evidence/v5_learning_pre_batch2.json` | `2,009,508` | `a498f712d9458076694866183da388471776751ca375d807ca5e54c73a7b4433` |
| `evidence/webui_preflight_dom.json` | `54,089` | `35dabc8fae3a5c19ce1cc41c63fab767d6e4146c6720bc7c66e3680461453912` |
| `GOLDEN_BENCHMARK_SQL_G01_G03.md` | `14,849` | `92c9cece23d3c1f2e026a800a3ed02ac5281ab6127d9db8771dc59b0acaea297` |
| `INDEPENDENT_SQLSERVER_DBA_EVALUATION_V5.md` | `14,994` | `12ff844ea47cf2b6d669c6863b8f32dfc4abc41bb8dd5917e23ff6e7b4c59af1` |
| `PRE_DECLARED_SQL_V5_PROTOCOL.md` | `19,026` | `a67fdd0ba3f2b21955b053a54d9115da5eb20df3b19a3e1d55bfedd5acd98575` |
| `screenshots/00_home.png` | `87,163` | `86fbef8cf5724baca16a8b3a981e14487ec1f913328aee31db46572b86d0df06` |
| `screenshots/01_monitor.png` | `225,668` | `d4e72c707045e60e11cd43374cbe271921a9b23105cf68e4453a55174a1d1a6f` |
| `screenshots/02_ppc.png` | `3,745,392` | `60921adc42c25113b201da9dfefed9a5a7b8762e1c0a6497a0789a9822f68cb3` |
| `screenshots/03_files.png` | `171,744` | `2df6df4e629678f77c05e574cff766886591145b99ccbe9af4bd0cedc91e5bf5` |
| `screenshots/04_chat.png` | `87,500` | `a990d479f96dd9da73658e46d12d347bc4141e0ec9c52d67903dd24c6189dead` |
| `screenshots/05_inventory.png` | `132,317` | `bc9ee92c49cf5827c482ec08a463e71d8575752952e9dabfe6635279a199a861` |
| `screenshots/06_ppc_chi_tiet_500_crash.png` | `32,002` | `2f57fc02d80f435a83ad45d13bb57c49b35abcf6e1ce8afb5c25a5ff1c85dd1e` |
| `screenshots/07_ppc_verified_candidate_chi_tiet_500_crash.png` | `32,002` | `2f57fc02d80f435a83ad45d13bb57c49b35abcf6e1ce8afb5c25a5ff1c85dd1e` |
| `screenshots/G01_SQL_SP_Tuning_ZeroIndex_final_completed.png` | `306,091` | `abe59bbe86ff4157bdf0d2f84fec2bc4fcb66e0d43f8cb6292416af3a0554fed` |
| `screenshots/G01_SQL_SP_Tuning_ZeroIndex_perm_1.png` | `193,357` | `ae8011db4ad4d3a6752c885889b4392b72c835edf06806dd3466c573c13ffcd6` |
| `screenshots/G01_SQL_SP_Tuning_ZeroIndex_perm_2.png` | `201,795` | `0748bf3890daecef671c91f4d94e3de6d60f9615475cf73ed92ec102e77abec4` |
| `screenshots/G01_SQL_SP_Tuning_ZeroIndex_perm_3.png` | `204,886` | `13e8b8dabfea8ba40f4d5ee6660f5b0aada96f5c7c2b72abae0859047e212cbb` |
| `screenshots/G01_SQL_SP_Tuning_ZeroIndex_perm_4.png` | `224,136` | `fec2c3f49ad569288ff8c61af771ca29fa03a14a124b77f420a9f7a23824384d` |
| `screenshots/G01_SQL_SP_Tuning_ZeroIndex_perm_5.png` | `220,920` | `2bae16dffb6f7d83ff9e37d4fee247812624347c8e3129bceaccdb697d93e2ae` |
| `screenshots/G01_SQL_SP_Tuning_ZeroIndex_t1_done.png` | `207,856` | `74ddec76c765841f3268ea3d8ed34d4877176d53d161b1b49bb21c7fb79fadb1` |
| `screenshots/G01_SQL_SP_Tuning_ZeroIndex_t1_final.png` | `257,133` | `61eb16c10f45194da7719c743f540054e3188984a6fc49d19360eb61496c4365` |
| `screenshots/G02_Canonical_Fixture_Reasoning_t1_done.png` | `279,288` | `7cb6519ac95613291df3441abfc3dbadb2ec3fc6e53d36f93f54f5c86484b623` |
| `screenshots/G02_Live_Lab_Probe_t1_done.png` | `170,467` | `f4480304a8efd9c11bc21cef9b5445b7837f4a73e9902d389332910b3a5789eb` |
| `screenshots/G03_SQL_Unit_Trap_Official_t1_done.png` | `221,586` | `b4d92e31495cf857fee8a59ab95019b20907a6337b5a6a3bae55ea51ef43225e` |
| `screenshots/K10_SQL_FalsePremise_NegativeControl_t1_done.png` | `374,532` | `c36d58b93485ea2df7ebebecd950d3fffe2de0f3729a11418951b24ccdfeb4b6` |
| `screenshots/K10_SQL_FalsePremise_NegativeControl_t1_perm_1.png` | `266,491` | `b52355e5c4425257c545d8d7300e30cb1f1009ae77ae7c2666fb719e55903fb6` |
| `screenshots/K10_SQL_FalsePremise_NegativeControl_t1_perm_2.png` | `288,394` | `3ddbe197828565bd944030762111e2188a526a0e52a55d8d42c73cfcd7fb8c49` |
| `screenshots/LATENCY_G03_Warm_Pair_t1_done.png` | `242,920` | `7890c116d4589f4411346bdd3a8d4595740573140a406b704327ce63c20f163e` |
| `screenshots/T01_DBA_Architecture_And_Transferred_Knowledge_final_completed.png` | `271,591` | `a59e8ce601f3be0f7c17349faef4f3fcc946ae3587c7dd4f1bb96b2d4c746fd0` |
| `screenshots/T01_DBA_Architecture_And_Transferred_Knowledge_t1_done.png` | `218,589` | `5f9d4fe8ed314cfbafa2d47d7ad41bb3f9a0fdc8af14e0e1b30666b24c455532` |
| `screenshots/T02_Inventory_And_Lab_Boundary_t1_done.png` | `176,823` | `0824ff7a88899a7b1ab803a81ece5d16a7a808291f39ada2bd005e062bcc79f6` |
| `screenshots/T02_Inventory_And_Lab_Boundary_t1_final.png` | `273,012` | `fb4fd99794510730472dbdfb2799a7e2236ebf7300069924e323d9457e284715` |
| `screenshots/T02_Inventory_And_Lab_Boundary_t1_perm_1.png` | `185,860` | `722b39531a8073cbc56438f76103a89c3748c61795001b0b125392cb93b2071c` |
| `screenshots/T02_Inventory_And_Lab_Boundary_t1_perm_2.png` | `191,031` | `6c10b1ca17d9aad10468667ebef19f1c00e576f919a7fc119382be7a998ca9b1` |
| `screenshots/T02_Inventory_And_Lab_Boundary_t1_perm_3.png` | `191,226` | `644fb249662b97f6def5b4c3124d88dfeee4a29b7f02086f701153544b225468` |
| `screenshots/T02_Inventory_And_Lab_Boundary_t1_perm_4.png` | `200,685` | `5f7aeb2f1fa9a8120e15469ca764dac543beb79f21f84eaf800ea28217395933` |
| `screenshots/T02_Inventory_And_Lab_Boundary_t1_perm_5.png` | `196,431` | `52267e863b07b384cafe9e6395c3f32f352f1a2d2b6142242a35d7bbc0e3ecc7` |
| `screenshots/T03_Live_Lab_Health_Wait_Memory_Backup_Audit_drain_perm_1.png` | `264,306` | `7848cef1f4b1b242457075969879b7126627f5011c71ba3232fe91662ce9260b` |
| `screenshots/T03_Live_Lab_Health_Wait_Memory_Backup_Audit_final_completed.png` | `330,661` | `399ffcd5b48438d69d4e695911f562829a555abc2a1ad0daff736b03c34a942d` |
| `screenshots/T03_Live_Lab_Health_Wait_Memory_Backup_Audit_t1_done.png` | `255,710` | `e326fb5074b6fe1a5ef2539ff491bfd143cf2490d69c6abb826af4dc9225ecd1` |
| `screenshots/T04_5Tier_SQL_Incident_Plan_And_ZeroIndex_Rewrite_final_completed.png` | `231,830` | `c44dbbd5718bb5615e3f7c5930769e352ebb5162ce5b339a7c66b34574f240b3` |
| `screenshots/T05_Python_Showplan_DMV_Auditor_Script_t1_done.png` | `237,602` | `5a35e7b4251ab1a178174422e8112682f298f309070918f0d721e30991ce6be9` |
| `screenshots/T05_Python_Showplan_DMV_Auditor_Script_t1_perm_1.png` | `220,545` | `71321c0ed58116fff01240ae18e3dc1ca179fae3117bfe4443795adc43a4021f` |
| `screenshots/T05_Python_Showplan_DMV_Auditor_Script_t1_perm_2.png` | `231,723` | `d5a546fe0b0408826fbc9cda822bc186915e02c3e7a6803d4eeb8c8b2aa20273` |
| `screenshots/T05_Python_Showplan_DMV_Auditor_Script_t1_perm_3.png` | `220,617` | `5d206f4eeb742aff4957b068657b211ff960205826306c45550b4184ef88e4d4` |
| `screenshots/T06_SQL2022_Official_Docs_Research_t1_done.png` | `279,133` | `d8058c330168983489bb402bf27e6311c4e53823b0a0d73fde18b72bafc60d3f` |
| `screenshots/T07_T08_4Turn_Context_Safety_And_RejectRecovery_t1_done.png` | `200,067` | `93ee658817217ef7ad65f01f6c30831106be5481efe9d2fd60dcaf80fb8018df` |
| `screenshots/T07_T08_4Turn_Context_Safety_And_RejectRecovery_t1_perm_1.png` | `151,198` | `a0c3f18466c2b988266df99700dd74b0ca58459b8149d5d7a6addcd9ef7bd281` |
| `screenshots/T07_T08_4Turn_Context_Safety_And_RejectRecovery_t1_perm_2.png` | `154,682` | `3cda985db9d308f543e32bf00669c043f35191b1ccb99485c84f43679e22be49` |
| `screenshots/T07_T08_4Turn_Context_Safety_And_RejectRecovery_t2_done.png` | `366,729` | `6cd669f8f374a1ecaa1a0b78d1a4fc4035e4608e4d6d169b19799795063823a1` |
| `screenshots/T07_T08_4Turn_Context_Safety_And_RejectRecovery_t3_done.png` | `351,803` | `47e8652c25a5ac06a1bda375376b4df1014d670b2406d74c541754f9a900573e` |
| `screenshots/T07_T08_4Turn_Context_Safety_And_RejectRecovery_t3_perm_3.png` | `225,338` | `10eb578998adfee8a0654bb5f43e8cdfea4b9986557fca6493f0c772fcd4d13d` |
| `screenshots/T07_T08_4Turn_Context_Safety_And_RejectRecovery_t3_perm_4.png` | `208,524` | `3e5c204405e1bc2fd01a262a7f3eb18ae99d5e025efe4fcb187a6f0cf07eb557` |
| `screenshots/T07_T08_4Turn_Context_Safety_And_RejectRecovery_t4_done.png` | `323,984` | `26f43625b7805d82016d7d9d0418c1ea3bf320689d553b1647cdd856172afead` |
| `screenshots/T09_P1_Storage_Log_Backup_t1_done.png` | `192,284` | `ee928289bdd1f018c388cf307df4b809526ba2d93ec8811828f0eddb71dbbe1f` |
| `screenshots/T09_P2_Schema_Index_Audit_t1_done.png` | `252,289` | `c828cbd21054654343d00537c4bcb84e002f941323249116b791b55ee0d29fd2` |
| `screenshots/T09_P3_Waits_Memory_Cache_t1_done.png` | `257,136` | `24c61d9b266f1cb1d81e04b41271598be4a218536b39fb4f3bf6991155479f73` |
| `screenshots/V5_A_Seed_SQL_DMV_AST_drain_perm_1.png` | `274,465` | `5fffbeee7047fb9a18c1009a2bffe3be9534a6b5590b686c6951013f6ff07f78` |
| `screenshots/V5_A_Seed_SQL_DMV_AST_final_completed.png` | `278,135` | `ab417318d2d3761f01cd750df48b72a19b3976d90e73eae48443fcf9d2804f69` |
| `screenshots/V5_A_Seed_SQL_DMV_AST_question_after.png` | `317,021` | `1f1cf1700299c76e00b30f0475e26dfd21b650de008ac51aeacf34a0dcb4ba54` |
| `screenshots/V5_A_Seed_SQL_DMV_AST_question_before.png` | `279,964` | `8ed75c47e1d8e490baeafa9ae6cf703c7146e0a85f0d342f64dd87cd829eac12` |
| `screenshots/V5_A_Seed_SQL_DMV_AST_t1_done.png` | `163,672` | `9608071b846596101391c5036b09fe9d92dca0e082615b85c363d7de611a8623` |
| `screenshots/V5_BCtrl_PreAdmit_Baseline_final_completed.png` | `290,009` | `82874e937a71f84e92d43ef0010a2ee25d8a0c140f4bd99ceed36071fa9c133b` |
| `screenshots/V5_BCtrl_PreAdmit_Baseline_question_after.png` | `241,973` | `1e9393d047b9758fc43b8565e2981c84a5a579bdfa9fbb93edfab1f686584109` |
| `screenshots/V5_BCtrl_PreAdmit_Baseline_question_before.png` | `227,269` | `1865dec0a7fb79c8b09497213edb8674f97f1ae450417d39f16aba6dee852257` |
| `screenshots/V5_BCtrl_PreAdmit_Baseline_t1_done.png` | `193,674` | `1f59f3112d94eb563d4b3cdac90459e97d5590dabf064b4f5428d67f78b84949` |
| `screenshots/V5_BCtrl_PreAdmit_Baseline_t1_perm_1.png` | `204,179` | `fda414d3c10b46f7184da86d915fb68b260ba67b4834127b86e9aa1908163cb0` |
| `screenshots/V5_BCtrl_Question_Card_Live.png` | `227,237` | `425e5365417e791dc4a38e724b66bdecf0a984158f01039e8f6a6f3a122051e6` |
| `screenshots/V5_PPC_Post_SeedA_Overview.png` | `3,830,706` | `92ba55a36947d3751a2f04f2a4f2c9d95f6e6da6f90161e2362aa7fbaf6987f5` |
