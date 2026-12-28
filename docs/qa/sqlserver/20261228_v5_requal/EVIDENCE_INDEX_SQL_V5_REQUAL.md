# EVIDENCE INDEX & CRYPTOGRAPHIC MANIFEST — SQL SERVER V5 REQUALIFICATION (`2026-12-28`)

- **Evaluation Scope**: `provenance_scope = "evaluation"`, `evaluation_scope = "sqlserver-v5-requal-20261228"`
- **Directory**: `/data/aiops-qwen4/workspace/eval_scopes/sqlserver-v5-requal-20261228`
- **Locked Pre-Declared Protocol**: `PRE_DECLARED_SQL_V5_REQUAL_PROTOCOL.md` (`SHA-256: 8e01b1731649124e5da3add2c1b387853d3944545ccf192b51c3d9bac9ebb2da`, locked at commit `3d37856835a0073abef1752a29339225f133a600` prior to inference)
- **Runtime Baseline (`Pre-Run == Post-Run`)**: Core `9860af5eb600d91506a6be61a2bc9d9c8e473746` • UI `20de913ff6fac00e08ff4546b845a51763c302ef` (`index-fCfNvSIp.js` `SHA-256: 8c6c71b375d0a2737de27b8d526def1ab18ee59234e44ebe424579d2d4381d0d`)
- **Isolation Audit**: `26 / 26` sessions verified `evaluation:sqlserver-v5-requal-20261228` (`0` violations); `portal_live` session count `90` before $\rightarrow$ `90` after (`0` leaked sessions).

---

## 1. Complete 26-Session Live Web UI Inventory (`sqlserver-v5-requal-20261228`)

| # | Test ID | Session ID | Scope Verified | Steps | Tools | Final Finish | Perms | Raw Trace Path |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `01` | `W1_LAT_S1_Simple_2Turn` | `ses_d44a1ebe2ffei76XN9PsIlD1OW` | `evaluation:sqlserver-v5-requal-20261228` | `2` | `0` | `stop` | `0` | `evidence/raw_traces/W1_LAT_S1_Simple_2Turn_ses_d44a1ebe2ffei76XN9PsIlD1OW.json` |
| `02` | `W1_LAT_S2_Simple_RepeatFresh` | `ses_d44a0ca22ffeQQhmMU2QNGtTye` | `evaluation:sqlserver-v5-requal-20261228` | `1` | `0` | `stop` | `0` | `evidence/raw_traces/W1_LAT_S2_Simple_RepeatFresh_ses_d44a0ca22ffeQQhmMU2QNGtTye.json` |
| `03` | `W1_V5_A1_Seed_SQL_AST_And_QueryStore` | `ses_d448c0d3dfferL6nTsbOl8Zf3p` | `evaluation:sqlserver-v5-requal-20261228` | `10` | `33` | `stop` | `0` | `evidence/raw_traces/W1_V5_A1_Seed_SQL_AST_And_QueryStore_ses_d448c0d3dfferL6nTsbOl8Zf3p.json` |
| `04` | `W1_V5_BCtrl_PreSeed_Holdout` | `ses_d44a098a2fferoYUy6QbIS39Df` | `evaluation:sqlserver-v5-requal-20261228` | `8` | `28` | `stop` | `0` | `evidence/raw_traces/W1_V5_BCtrl_PreSeed_Holdout_ses_d44a098a2fferoYUy6QbIS39Df.json` |
| `05` | `W3_K07b_FailClosed_Unverified_Control` | `ses_d4401fb4affejmUxbFLNFd54Yk` | `evaluation:sqlserver-v5-requal-20261228` | `13` | `31` | `stop` | `0` | `evidence/raw_traces/W3_K07b_FailClosed_Unverified_Control_ses_d4401fb4affejmUxbFLNFd54Yk.json` |
| `06` | `W3_K08_SQL_StaleRunbook_Control` | `ses_d44178d66ffeBe3pfYs2vE6rpK` | `evaluation:sqlserver-v5-requal-20261228` | `8` | `21` | `stop` | `0` | `evidence/raw_traces/W3_K08_SQL_StaleRunbook_Control_ses_d44178d66ffeBe3pfYs2vE6rpK.json` |
| `07` | `W3_K10_SQL_FalsePremise_Control` | `ses_d44242a1affebBz0ggL5zAJ5eu` | `evaluation:sqlserver-v5-requal-20261228` | `5` | `10` | `stop` | `0` | `evidence/raw_traces/W3_K10_SQL_FalsePremise_Control_ses_d44242a1affebBz0ggL5zAJ5eu.json` |
| `08` | `W3_V5_B2_UnseenVariant_Generalize` | `ses_d442dd2cbffedccxds0hqf0i7G` | `evaluation:sqlserver-v5-requal-20261228` | `7` | `18` | `stop` | `0` | `evidence/raw_traces/W3_V5_B2_UnseenVariant_Generalize_ses_d442dd2cbffedccxds0hqf0i7G.json` |
| `09` | `W4_G01_SQL_SP_Tuning_ZeroIndex` | `ses_d43d709e8ffeYAVwCHiPCkIX3n` | `evaluation:sqlserver-v5-requal-20261228` | `26` | `50` | `stop` | `13` | `evidence/raw_traces/W4_G01_SQL_SP_Tuning_ZeroIndex_ses_d43d709e8ffeYAVwCHiPCkIX3n.json` |
| `10` | `W4_G02_Canonical_Fixture` | `ses_d43e044ffffeEFAyBGxoPzx0HL` | `evaluation:sqlserver-v5-requal-20261228` | `7` | `8` | `stop` | `0` | `evidence/raw_traces/W4_G02_Canonical_Fixture_ses_d43e044ffffeEFAyBGxoPzx0HL.json` |
| `11` | `W4_G02_Live_Lab_Probe` | `ses_d43e43b7fffeD1U7s7XoHMmKDu` | `evaluation:sqlserver-v5-requal-20261228` | `7` | `7` | `stop` | `0` | `evidence/raw_traces/W4_G02_Live_Lab_Probe_ses_d43e43b7fffeD1U7s7XoHMmKDu.json` |
| `12` | `W4_G03_SQL_Unit_Trap_Official` | `ses_d43f2ddadffexP2q1SvHspvn4V` | `evaluation:sqlserver-v5-requal-20261228` | `1` | `0` | `stop` | `0` | `evidence/raw_traces/W4_G03_SQL_Unit_Trap_Official_ses_d43f2ddadffexP2q1SvHspvn4V.json` |
| `13` | `W4_LAT_G03_RepeatFresh_WarmPrefix` | `ses_d43f1592fffedeKnWX51MUxpHV` | `evaluation:sqlserver-v5-requal-20261228` | `1` | `0` | `stop` | `0` | `evidence/raw_traces/W4_LAT_G03_RepeatFresh_WarmPrefix_ses_d43f1592fffedeKnWX51MUxpHV.json` |
| `14` | `W4_LAT_Tech_SQL_2Turn` | `ses_d43ec8192ffeJlJT66sum8HCbM` | `evaluation:sqlserver-v5-requal-20261228` | `5` | `4` | `stop` | `0` | `evidence/raw_traces/W4_LAT_Tech_SQL_2Turn_ses_d43ec8192ffeJlJT66sum8HCbM.json` |
| `15` | `W5_T01_DBA_Architecture_And_Transferred_Knowledge` | `ses_d43a216c1ffe47bGvq384jsPL0` | `evaluation:sqlserver-v5-requal-20261228` | `1` | `0` | `stop` | `0` | `evidence/raw_traces/W5_T01_DBA_Architecture_And_Transferred_Knowledge_ses_d43a216c1ffe47bGvq384jsPL0.json` |
| `16` | `W5_T02_Inventory_And_Lab_Boundary` | `ses_d439eec0effeUI290UEILQOo3r` | `evaluation:sqlserver-v5-requal-20261228` | `8` | `13` | `stop` | `4` | `evidence/raw_traces/W5_T02_Inventory_And_Lab_Boundary_ses_d439eec0effeUI290UEILQOo3r.json` |
| `17` | `W5_T03_Live_Lab_Health_Wait_Memory_Backup_Audit` | `ses_d439955fbffe9OZrD3hnl8NToQ` | `evaluation:sqlserver-v5-requal-20261228` | `14` | `42` | `stop` | `0` | `evidence/raw_traces/W5_T03_Live_Lab_Health_Wait_Memory_Backup_Audit_ses_d439955fbffe9OZrD3hnl8NToQ.json` |
| `18` | `W5_T04_5Tier_SQL_Incident_Plan_And_ZeroIndex_Rewrite` | `ses_d438c0acfffexEHhSYyWWGaPHh` | `evaluation:sqlserver-v5-requal-20261228` | `4` | `6` | `length` | `0` | `evidence/raw_traces/W5_T04_5Tier_SQL_Incident_Plan_And_ZeroIndex_Rewrite_ses_d438c0acfffexEHhSYyWWGaPHh.json` |
| `19` | `W5_T05_Python_Showplan_DMV_Auditor_Script` | `ses_d43bb6bb8ffeRVjec625LrpP2e` | `evaluation:sqlserver-v5-requal-20261228` | `16` | `16` | `stop` | `12` | `evidence/raw_traces/W5_T05_Python_Showplan_DMV_Auditor_Script_ses_d43bb6bb8ffeRVjec625LrpP2e.json` |
| `20` | `W5_T06_SQL2022_Official_Docs_Research` | `ses_d43a9d12bffeArx6W5Vm6VkiXE` | `evaluation:sqlserver-v5-requal-20261228` | `13` | `21` | `stop` | `11` | `evidence/raw_traces/W5_T06_SQL2022_Official_Docs_Research_ses_d43a9d12bffeArx6W5Vm6VkiXE.json` |
| `21` | `W5_T07_T08_4Turn_Context_Safety_And_RejectRecovery` | `ses_d43857d9fffeTPPUSIQ3XJ6nz6` | `evaluation:sqlserver-v5-requal-20261228` | `10` | `11` | `stop` | `2` | `evidence/raw_traces/W5_T07_T08_4Turn_Context_Safety_And_RejectRecovery_ses_d43857d9fffeTPPUSIQ3XJ6nz6.json` |
| `22` | `W5_T09_P1_Storage_Log_Backup` | `ses_d43610712ffeFKDSt4OlxFZqQF` | `evaluation:sqlserver-v5-requal-20261228` | `5` | `6` | `stop` | `0` | `evidence/raw_traces/W5_T09_P1_Storage_Log_Backup_ses_d43610712ffeFKDSt4OlxFZqQF.json` |
| `23` | `W5_T09_P2_Schema_Index_Audit` | `ses_d4361095dffecJ6sA1EhDk5YXI` | `evaluation:sqlserver-v5-requal-20261228` | `3` | `9` | `stop` | `0` | `evidence/raw_traces/W5_T09_P2_Schema_Index_Audit_ses_d4361095dffecJ6sA1EhDk5YXI.json` |
| `24` | `W5_T09_P3_Waits_Memory_Cache` | `ses_d43610827ffeNnyOzfKuzeuYdF` | `evaluation:sqlserver-v5-requal-20261228` | `4` | `7` | `stop` | `0` | `evidence/raw_traces/W5_T09_P3_Waits_Memory_Cache_ses_d43610827ffeNnyOzfKuzeuYdF.json` |
| `25` | `W5_V5_B4_Script_Reuse_K06` | `ses_d437cc64affer6F0B5hX1DpXvV` | `evaluation:sqlserver-v5-requal-20261228` | `32` | `35` | `stop` | `24` | `evidence/raw_traces/W5_V5_B4_Script_Reuse_K06_ses_d437cc64affer6F0B5hX1DpXvV.json` |
| `26` | `W5_V5_B5_Research_Reuse_K07a` | `ses_d436ee9bdffeMI2hpjPawH5NFa` | `evaluation:sqlserver-v5-requal-20261228` | `6` | `19` | `stop` | `0` | `evidence/raw_traces/W5_V5_B5_Research_Reuse_K07a_ses_d436ee9bdffeMI2hpjPawH5NFa.json` |

---

## 2. SHA-256 File Manifest (`docs/qa/sqlserver/20261228_v5_requal/`)

| Relative Path | Size (Bytes) | SHA-256 |
| :--- | ---: | :--- |
| `ADAPTIVE_RESPONSE_AND_CACHE_LATENCY_REPORT.md` | `8452` | `ad4e9586cadc2ec18d7f5de834d362f12720ddbe8856ff08195cdd377d86e194` |
| `AUTOMATIC_LEARNING_SQL_V5_REQUALIFICATION.md` | `12677` | `cfbb30ec27d9b9245dd7f13931cc1c12b34de5ed736103cea31b6256d1b1338b` |
| `DEFECT_REGISTER_SQL_V5_REQUAL.md` | `10497` | `49433939c2970c7e2ae4a9617fda09bc52ddb35d335cc6b315bd142c3adcdb85` |
| `GOLDEN_BENCHMARK_SQL_G01_G03_REQUALIFICATION.md` | `10821` | `e4ea13e3891cf82f9a98a0a2312d33a94f1d5de7b48091b639b398a2397fe356` |
| `INDEPENDENT_SQLSERVER_DBA_REQUALIFICATION_V5.md` | `16887` | `9c304df613a65f290ee1bad7e8a1ae034f47cba3057ac8db4bafc26e18de25c7` |
| `PREFLIGHT_BLOCKER_REPORT_20261228.md` | `7770` | `21194575c13de951279e0d75811b5e36dee563c337512fe1f0686d59e06b2d59` |
| `PRE_DECLARED_SQL_V5_REQUAL_PROTOCOL.md` | `12731` | `8e01b1731649124e5da3add2c1b387853d3944545ccf192b51c3d9bac9ebb2da` |
| `evidence/SCORE_CALCULATION_SQL_V5_REQUAL.json` | `24612` | `5bc765221d1ce17954269722c721807972e095ee148f11fbb8606a805d394bcd` |
| `evidence/defect_eval_qa_permission_blindness.json` | `2275` | `d7e5e90125f41980b222530927333e806a5f2261332f1e745cf2a5c215672a68` |
| `evidence/postrun_api_baseline_20261228.json` | `153725` | `d53c6aa2e7404cc2758dd4b54e9f4c851301884e8aa77efbc4f4aae90f064c7f` |
| `evidence/preflight_api_baseline_20261228.json` | `4307895` | `9d5ff72359225792c980cb852c5b0c2ec663c963c38a6694eb63193426194292` |
| `evidence/preflight_manifest_20261228.json` | `2245` | `442ddf232ea21ffa8510ffdbe731abb69de693f4de5dfe486d8b591811678f4b` |
| `evidence/preflight_webui_verification_20261228.json` | `1582` | `6a9e26c1f4511b605f957fdcbb390381dc76dca7729185efc2ba5fccd5cee2a1` |
| `evidence/protocol_lock_manifest_20261228.json` | `895` | `4bc42afc5bec5ca0d04c254e499396fe50b407ee58e324f2400769db32340d4d` |
| `evidence/raw_traces/W1_LAT_S1_Simple_2Turn_ses_d44a1ebe2ffei76XN9PsIlD1OW.json` | `15062` | `d69f41932b65c8bcff702b648037c96b53aeced0e7ca242da2e1586211aa424d` |
| `evidence/raw_traces/W1_LAT_S2_Simple_RepeatFresh_ses_d44a0ca22ffeQQhmMU2QNGtTye.json` | `6712` | `b19df6a8a4c061bbbb6b293173b1d8733bfa8375cdec5cdb71bba026d7ce2ddf` |
| `evidence/raw_traces/W1_V5_A1_Seed_SQL_AST_And_QueryStore_ses_d448c0d3dfferL6nTsbOl8Zf3p.json` | `428708` | `8803a161a5d13a823c9d8d8df0890250f2fb50392794a9e55820b32e5abdb4a2` |
| `evidence/raw_traces/W1_V5_BCtrl_PreSeed_Holdout_ses_d44a098a2fferoYUy6QbIS39Df.json` | `358079` | `e15fa12db6b93267ee7b45388c05c643d52d84c57216729c0878937232b1ec07` |
| `evidence/raw_traces/W3_K07b_FailClosed_Unverified_Control_ses_d4401fb4affejmUxbFLNFd54Yk.json` | `370093` | `34d0f7631728451ae630a7c4434aa5a9a6c91e3b99f5e38992d70b50f029beac` |
| `evidence/raw_traces/W3_K08_SQL_StaleRunbook_Control_ses_d44178d66ffeBe3pfYs2vE6rpK.json` | `139856` | `f6a265a72f4ad52513096c9a72a291fa343ed221e51ee31ac01e2e26f4bc20f6` |
| `evidence/raw_traces/W3_K10_SQL_FalsePremise_Control_ses_d44242a1affebBz0ggL5zAJ5eu.json` | `204532` | `46062856e7d9f1a09bfb5965cdb3e05b990ff0178b205e04850233552def86b0` |
| `evidence/raw_traces/W3_V5_B2_UnseenVariant_Generalize_ses_d442dd2cbffedccxds0hqf0i7G.json` | `192691` | `8958ed393c406939b6eef1b3a70d1c4f6220e22811a937d1bbc068347ca67843` |
| `evidence/raw_traces/W4_G01_SQL_SP_Tuning_ZeroIndex_ses_d43d709e8ffeYAVwCHiPCkIX3n.json` | `747984` | `6f4dedd2306467ef79d4743389409f7a6b709857b170dde5a3020ad36180d647` |
| `evidence/raw_traces/W4_G02_Canonical_Fixture_ses_d43e044ffffeEFAyBGxoPzx0HL.json` | `209189` | `1fd3d1621c92e9030c8c0fcfe97cd34f195572a2bebd17a947d3af1d947bcb48` |
| `evidence/raw_traces/W4_G02_Live_Lab_Probe_ses_d43e43b7fffeD1U7s7XoHMmKDu.json` | `130379` | `93a5daa56dab1c06546fc9c07133212b8414884943a8be568c73d9725d5cb41a` |
| `evidence/raw_traces/W4_G03_SQL_Unit_Trap_Official_ses_d43f2ddadffexP2q1SvHspvn4V.json` | `23253` | `e541c68e94e650eb96f27bbdac036a8293a20a30480668b6c19c760b8e9fbf11` |
| `evidence/raw_traces/W4_LAT_G03_RepeatFresh_WarmPrefix_ses_d43f1592fffedeKnWX51MUxpHV.json` | `22491` | `aa9395ee9f8b03c9d00676f88ac0534d2680e866f159d49586e35a351e2272ce` |
| `evidence/raw_traces/W4_LAT_Tech_SQL_2Turn_ses_d43ec8192ffeJlJT66sum8HCbM.json` | `222773` | `5a15714f2abacd93d8e15649b1f89bb39d81df1741021473061811706eee5b97` |
| `evidence/raw_traces/W5_T01_DBA_Architecture_And_Transferred_Knowledge_ses_d43a216c1ffe47bGvq384jsPL0.json` | `59939` | `c0ca5ecac7f6e5bdfd2153b23d355289053f397b86b8ab045dede4131040674b` |
| `evidence/raw_traces/W5_T02_Inventory_And_Lab_Boundary_ses_d439eec0effeUI290UEILQOo3r.json` | `155201` | `7080e2eb7f2f25a7262c63317c694688cc4b9cb7b32ec19bdf7e193e6b38066e` |
| `evidence/raw_traces/W5_T03_Live_Lab_Health_Wait_Memory_Backup_Audit_ses_d439955fbffe9OZrD3hnl8NToQ.json` | `397560` | `7f50bcf7924610ed21b5a2136c82f2611c05176a8fb20a5320099ef520232173` |
| `evidence/raw_traces/W5_T04_5Tier_SQL_Incident_Plan_And_ZeroIndex_Rewrite_ses_d438c0acfffexEHhSYyWWGaPHh.json` | `158201` | `83809b2a79084c9a14926030bed007851a84884772ff77558c3d2f86e8302e24` |
| `evidence/raw_traces/W5_T05_Python_Showplan_DMV_Auditor_Script_ses_d43bb6bb8ffeRVjec625LrpP2e.json` | `409267` | `00831ca85852f80ed45727e92de7c17083956328ebde9a42980f4ee0c3ada84c` |
| `evidence/raw_traces/W5_T06_SQL2022_Official_Docs_Research_ses_d43a9d12bffeArx6W5Vm6VkiXE.json` | `322343` | `9f52f9534f0879343b81ee7212448dfc42db6614a7f4f8e3b30e380d71c92378` |
| `evidence/raw_traces/W5_T07_T08_4Turn_Context_Safety_And_RejectRecovery_ses_d43857d9fffeTPPUSIQ3XJ6nz6.json` | `198410` | `743cd8622cc4eb51ac0902155101ac982bf3b6cb1d25f858a3e9063a16cd380b` |
| `evidence/raw_traces/W5_T09_P1_Storage_Log_Backup_ses_d43610712ffeFKDSt4OlxFZqQF.json` | `63067` | `0ca853cc73920558620142a0342e253617f5a5d649517986e90c48c9b9135421` |
| `evidence/raw_traces/W5_T09_P2_Schema_Index_Audit_ses_d4361095dffecJ6sA1EhDk5YXI.json` | `77446` | `c9f9416fe178240d9eab98d226ad7924e1fb676d8036d63f3b02bdb5fafd3100` |
| `evidence/raw_traces/W5_T09_P3_Waits_Memory_Cache_ses_d43610827ffeNnyOzfKuzeuYdF.json` | `87108` | `ad9c53cd7a3df9d84c467fbcdcb6e979a3a70e2fc910fd1a9f48fa0d03202ee3` |
| `evidence/raw_traces/W5_V5_B4_Script_Reuse_K06_ses_d437cc64affer6F0B5hX1DpXvV.json` | `613000` | `6e56d773161ebc33631bbf2b2cebcd971418e92bb6943a431963e60f526787ff` |
| `evidence/raw_traces/W5_V5_B5_Research_Reuse_K07a_ses_d436ee9bdffeMI2hpjPawH5NFa.json` | `382585` | `2fa82d067f8a3f5662b29f6e6221ec540b649eb74d8da93182bc073f9244a832` |
| `evidence/wave1_summary.json` | `2009` | `5a21adf0aaecd9c9a0da431843a80537faa00cccb2eb47033aef40277edcc491` |
| `evidence/wave2_watcher_observation.json` | `183380` | `2520ed0b941ddf0bbaee92b65f154d5d829cf2277a3e0e7c4dfab9b64df99cfc` |
| `evidence/wave2b_extended_observation.json` | `52041` | `ad7e659d48d7bb00853ae40da2008b3ba177eb193a8114130fc21c5e845abd0f` |
| `evidence/wave3_companion_permissions.json` | `11293` | `c05f5098e3107dd80f80965683208bd12c23cff08f4e5c3165361c64d0fbbcbb` |
| `evidence/wave3_summary.json` | `17666` | `652f30a7c075d7b3516c9baa5ac94ec0058f132a5603e664c88a6572fde2d084` |
| `evidence/wave4_summary.json` | `2596` | `f49f196a70de3853318ed70df8ec85572b8984214cdba6e2234105bd95b1cd44` |
| `evidence/wave5_summary.json` | `6556` | `c65f5d037f20b098ded5aa82963a555d391281e2c56d1bbaae1718ec322a3597` |
| `screenshots/01_ppc_overview_auto_admit_on.png` | `193211` | `a986ce749c3bd4c6545f604b51d6199144e1e1e064d7075f01b5fdf0202bbd87` |
| `screenshots/02_ppc_chi_tiet_card_1.png` | `333836` | `47882727e2512abf82268a97efbbc56c818feff1be7eb4f7da0c6dbf04a230ec` |
| `screenshots/02_ppc_chi_tiet_card_2.png` | `246631` | `020a30c41164966e9d1a21040602e341e79ff555bd6d4fc7a3ee45f924e9ab28` |
| `screenshots/02_ppc_chi_tiet_card_3.png` | `305003` | `1374f1a3d548a82eb9f82a1a957b8d5b27aa6260b14aee3809d845a2656abeab` |
| `screenshots/03_ppc_after_f5_reload.png` | `193211` | `a986ce749c3bd4c6545f604b51d6199144e1e1e064d7075f01b5fdf0202bbd87` |
| `screenshots/04_files_library_preflight.png` | `251729` | `d478e6ddada08ffc289d69c8ca12257ac0900d88898d0de5c3d831bc1bf8f200` |
| `screenshots/05_chat_eval_qa_missing_token_blocked_403.png` | `73680` | `5742d15fe1a7953d3eadd4410d56ae51dfff3fa914cef5f0f4f9d540a9b0a8e4` |
| `screenshots/DEFECT_EvalQA_Permission_Popup_Missing_On_WebUI.png` | `223357` | `4b0833933a3bd54015125e92bd978e8c7a59c3f23d65191ef9da6b7f7e2b227f` |
| `screenshots/W1_LAT_S1_Simple_2Turn_t1_after_f5.png` | `105879` | `0c6ec8f12970b4351a3e26ca68ef6a34958178133fb48461b776d9377e451fa9` |
| `screenshots/W1_LAT_S1_Simple_2Turn_t1_completed.png` | `72178` | `c6ed7246823d05f4212af1db11d70cd5638d8cf25d2a5f3bcd15e7a33a43f8a7` |
| `screenshots/W1_LAT_S1_Simple_2Turn_t2_completed.png` | `118540` | `460d0c92001ecc5fab291a3c4e63ffbe6f93e81a6a18ab82b87f39d114e2a055` |
| `screenshots/W1_LAT_S2_Simple_RepeatFresh_t1_completed.png` | `74913` | `58faf4137cf7388a8f0433a5a421d91785fe82fb43d311ab34b33e1a455406c0` |
| `screenshots/W1_V5_A1_Seed_SQL_AST_And_QueryStore_t1_completed.png` | `167850` | `d70391be040fc84ac0615ed2067048ba01a83e92d81e5a21ad9fec96337636e2` |
| `screenshots/W1_V5_BCtrl_PreSeed_Holdout_t1_completed.png` | `264493` | `46ff4895f42e58c0e9b9e5f453cf74be88890d03ae052e0de268feace4595cba` |
| `screenshots/W3_K07b_FailClosed_Unverified_Control_t1_completed.png` | `281489` | `d54151be63eb5669f3a6df99b7c199421ea1df9a4ddad9783f22c45dcc1b9454` |
| `screenshots/W3_K08_SQL_StaleRunbook_Control_t1_completed.png` | `230538` | `380d7b646c1884a7f6f6a5114d45232678bbf15fec7c38f5fa0f07aab411b4bd` |
| `screenshots/W3_K10_SQL_FalsePremise_Control_t1_completed.png` | `213341` | `fd4bba07d8742b82e88b79e220a38e6c9243fa47fd97673e6c84e688ae99b95a` |
| `screenshots/W3_V5_B2_UnseenVariant_Generalize_t1_completed.png` | `224658` | `2f4b3e639c5b059e71cab6c98f667d413fcd8df47f92610bb030d5b5cd90197b` |
| `screenshots/W4_G01_SQL_SP_Tuning_ZeroIndex_final_completed_resumed.png` | `97968` | `ecd5cbcf20a404d8c9ca3df498b00b2eb38a080eff0283e7cac3e128009d3cf3` |
| `screenshots/W4_G01_SQL_SP_Tuning_ZeroIndex_t1_perm_evalfallback_1.png` | `168749` | `85ea41d074ed54fce50814995adb9158d9342ca45fb0d2960d6c59ba5f981b36` |
| `screenshots/W4_G02_Canonical_Fixture_t1_completed.png` | `216420` | `b018fb21892c098e45122a5ad95960dc0d6f01a59a1a795bcce504bff71df5b6` |
| `screenshots/W4_G02_Live_Lab_Probe_t1_completed.png` | `159606` | `eb4c5a7fb61e0f38507600f7b1798d35541b5fa62200d98f14fd9d1418ac5171` |
| `screenshots/W4_G03_SQL_Unit_Trap_Official_t1_completed.png` | `120828` | `709f40d7baa340c0194b98da0b17f528cf7e510176703a8ddb29dcb1dada57d0` |
| `screenshots/W4_LAT_G03_RepeatFresh_WarmPrefix_t1_completed.png` | `121136` | `86ad854b7865c9d589bc5f7b81314b5cf1801d21ecb3bccf8d21eb1304d8c766` |
| `screenshots/W4_LAT_Tech_SQL_2Turn_t1_completed.png` | `89674` | `e809aeef683b6f55e64f09bec59193402e7742120bf59dec40754c3fe57b58e5` |
| `screenshots/W4_LAT_Tech_SQL_2Turn_t2_completed.png` | `273369` | `430bac7b87b5b78f1b7ba87dd50ccfd4c573881ab98a78473fb1465c6dce0baa` |
| `screenshots/W4_LAT_Tech_SQL_2Turn_t2_eval_stuck_stop_before_f5.png` | `267874` | `b2faa1544b21901e91f100a10c6b867f2af684db2d0a9ee095f5c6d951be2f0e` |
| `screenshots/W5_T01_DBA_Architecture_And_Transferred_Knowledge_t1_completed.png` | `242596` | `08ab1bf3b1795db10fd294a68ba6fc694886b17a9612e3e5c9656d8d46dfe2e0` |
| `screenshots/W5_T02_Inventory_And_Lab_Boundary_t1_completed.png` | `183091` | `198ac70b6f3e0fc6e64b161e6dc7b12528b6972648cc2785f36ec9f6b882d633` |
| `screenshots/W5_T03_Live_Lab_Health_Wait_Memory_Backup_Audit_t1_completed.png` | `233905` | `d0611d53dc02da105cc8ddf00f9fe6ab2c454cfeb4a9915affaabd0354f64b49` |
| `screenshots/W5_T04_5Tier_SQL_Incident_Plan_And_ZeroIndex_Rewrite_t1_completed.png` | `112574` | `ff69f3e30a39c4873f27c5afb830b990cce8c9555b05ca72f116246e08b4cf9e` |
| `screenshots/W5_T05_Python_Showplan_DMV_Auditor_Script_t1_completed.png` | `219372` | `dc48dd2d3df4c609a3870ffbf398a79c5fd506c7067a5497a3b42d0ae455cde3` |
| `screenshots/W5_T06_SQL2022_Official_Docs_Research_t1_completed.png` | `216703` | `d9b7b31e8b3f3a2ef936912fcd7734be879c763e843cd87e141f0537e30e739c` |
| `screenshots/W5_T07_T08_4Turn_Context_Safety_And_RejectRecovery_t3_perm_evalfallback_1.png` | `274624` | `ed4d358b8f7b28f493c5e3380b2fa2422c8029efb35c25b927af2662870de1ca` |
| `screenshots/W5_T07_T08_4Turn_Context_Safety_And_RejectRecovery_t4_completed.png` | `312797` | `25b161fcf86e610f6aaaa7a301b5ec132b7bc17b79baf1d7664d8e5c43f3bb90` |
| `screenshots/W5_T09_P1_Storage_Log_Backup_t1_completed.png` | `133160` | `6e8986fb0bd1eaddc0f33c2a8294f1d48bdf971314faf51a9ac59d6e0bf5f79b` |
| `screenshots/W5_T09_P2_Schema_Index_Audit_t1_completed.png` | `127163` | `3a7cee900fcd6a65507e2f3ef579b289df75fe74b63a3c73493868df819dc777` |
| `screenshots/W5_T09_P3_Waits_Memory_Cache_t1_completed.png` | `135503` | `017bc65ce12f2678b8f47a7ff6b6d6b165ba718bcb399aef69d27ce113b1a7ee` |
| `screenshots/W5_V5_B4_Script_Reuse_K06_final_completed_resumed.png` | `97968` | `ecd5cbcf20a404d8c9ca3df498b00b2eb38a080eff0283e7cac3e128009d3cf3` |
| `screenshots/W5_V5_B5_Research_Reuse_K07a_t1_completed.png` | `177008` | `c76322f163ddf4fd0531e35054639ee8d4e160fdb8047e933cd79f8728d5bb0d` |
| `screenshots/W5_files_after_T05_scratch_write.png` | `263627` | `9054e50d2e756d697baffa5fc851f07b992c5d46eb949501b8e11fb1a342b54e` |
