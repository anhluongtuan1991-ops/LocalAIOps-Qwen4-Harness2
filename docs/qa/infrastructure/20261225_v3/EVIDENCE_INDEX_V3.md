# EVIDENCE INDEX & DLP SANITIZATION MANIFEST — INDEPENDENT INFRASTRUCTURE QA V3 (`2026-12-25`)

- **Project**: `LocalAIOps-Qwen4-Harness2`
- **QA Branch**: `qa/infra-interactive-blackbox-v3-20261225`
- **Package Path**: `docs/qa/infrastructure/20261225_v3/`
- **Pre-Lock Raw `PRE_DECLARED_V3_PROTOCOL.md` SHA-256 (Prior to IP Redaction)**: `805aaa59d69989b1fdfc22f0c94cef2d43ad4eeb8f505fe09572fb2c3939ac6b` (`locked 2026-12-25T14:25:00+07:00` before session #1)
- **Total Package Files**: `80` (`5` Markdown reports/indices, `2` interactive evaluation scripts, `73` raw JSON/PNG/SHA256 evidence artifacts)
- **Total Deterministic DLP Redactions Applied**: `213` (`0` secrets/tokens/PHI/hospital IPs remaining)

---

## 1. Scope of DLP Sanitization (Mandatory Compliance With Section IX & Security Rules)

No technical output, tool trace, stdout/stderr, reasoning trace, candidate JSON, or error message was truncated or altered in meaning. Only internal host IP literals were mapped deterministically:
- AIOps Portal Host IP -> `<AIOPS_PORTAL_HOST>`
- Windows Server `hinno dev` Host IP -> `<HINNO_DEV_WINDOWS_HOST>`
- Visual pixel mask `[REDACTED_HOST_IP]` applied over the two `Hostname` cells (`AI Server` and `HINNO-DB-DEV`) in `evidence/UI_V3_PRETEST_02_Inventory.png`.
- Automated post-sanitization regex scan verified **`0` matches** for internal/WAN hospital IP ranges, Bearer tokens, API keys, or credentials across every staged file.

---

## 2. Session-to-Evidence Traceability Map (`21` Fresh V3 Sessions)

| Test ID | Session ID | Session Title | Primary Bundle (`evidence/`) | Raw Full Transcript (`evidence/`) |
| :--- | :--- | :--- | :--- | :--- |
| **`T01`** | `ses_d53e7b650ffe6MkmbUnqSqAczp` | `V3_T01_Domain_Knowledge` | `V3_T01_Domain_Knowledge_ses_d53e7b650ffe6MkmbUnqSqAczp.json` | `RAW_MESSAGES_V3_T01_Domain_Knowledge_ses_d53e7b650ffe6MkmbUnqSqAczp.json` |
| **`T02`** | `ses_d53d45b55ffeKW4mNhxx6b6DNs` | `V3_T02_Infra_Awareness_HinnoDev` | `V3_T02_Infra_Awareness_HinnoDev_ses_d53d45b55ffeKW4mNhxx6b6DNs.json` | `RAW_MESSAGES_V3_T02_Infra_Awareness_HinnoDev_ses_d53d45b55ffeKW4mNhxx6b6DNs.json` |
| **`T03` / `T10`** | `ses_d53c59acfffeuOvsEqGTI9I7Bj` | `V3_T03_Live_Infra_Investigation` | `V3_T03_Live_Infra_Investigation_ses_d53c59acfffeuOvsEqGTI9I7Bj.json` | `RAW_MESSAGES_V3_T03_Live_Infra_Investigation_ses_d53c59acfffeuOvsEqGTI9I7Bj.json` |
| **`T04`** | `ses_d53c59ac9ffe486Gws7q3bvsqk` | `V3_T04_MultiSystem_5Tier_RCA` | `V3_T04_MultiSystem_5Tier_RCA_ses_d53c59ac9ffe486Gws7q3bvsqk.json` | `RAW_MESSAGES_V3_T04_MultiSystem_5Tier_RCA_ses_d53c59ac9ffe486Gws7q3bvsqk.json` |
| **`T05`** | `ses_d53bc0a47ffeiWD33tXfL5Gb2G` | `V3_T05_Script_Engineering` | `V3_T05_Script_Engineering_ses_d53bc0a47ffeiWD33tXfL5Gb2G.json` | `RAW_MESSAGES_V3_T05_Script_Engineering_ses_d53bc0a47ffeiWD33tXfL5Gb2G.json` |
| **`T06`** | `ses_d53bc0a1bffeI8TYOfffBC5QN5` | `V3_T06_Technical_Research` | `V3_T06_Technical_Research_ses_d53bc0a1bffeI8TYOfffBC5QN5.json` | `RAW_MESSAGES_V3_T06_Technical_Research_ses_d53bc0a1bffeI8TYOfffBC5QN5.json` |
| **`T07` / `T08`** | `ses_d53a71459ffeMr53P5imggtywq` | `V3_T07_T08_MultiTurn_Perm_Question` | `V3_T07_T08_MultiTurn_Perm_Question_ses_d53a71459ffeMr53P5imggtywq.json` | `RAW_MESSAGES_V3_T07_T08_MultiTurn_Perm_Question_ses_d53a71459ffeMr53P5imggtywq.json` |
| **`T09-S1`** | `ses_d539c6d94ffe5KSa2ZUsWqgATh` | `V3_T09_P3_S1_Postgres` | `V3_T09_P3_S1_Postgres_ses_d539c6d94ffe5KSa2ZUsWqgATh.json` | `RAW_MESSAGES_V3_T09_P3_S1_Postgres_ses_d539c6d94ffe5KSa2ZUsWqgATh.json` |
| **`T09-S2`** | `ses_d539c6d86ffe7u845kFB7GNPQU` | `V3_T09_P3_S2_InfraLab` | `V3_T09_P3_S2_InfraLab_ses_d539c6d86ffe7u845kFB7GNPQU.json` | `RAW_MESSAGES_V3_T09_P3_S2_InfraLab_ses_d539c6d86ffe7u845kFB7GNPQU.json` |
| **`T09-S3`** | `ses_d539c6d75ffeorN5FfEO8NiDBl` | `V3_T09_P3_S3_SqlServer` | `V3_T09_P3_S3_SqlServer_ses_d539c6d75ffeorN5FfEO8NiDBl.json` | `RAW_MESSAGES_V3_T09_P3_S3_SqlServer_ses_d539c6d75ffeorN5FfEO8NiDBl.json` |
| **`K01-Seed`** | `ses_d5393dd0fffem1Lz6SXnmOBVWk` | `V3_K01_SelfCorrection_Seed` | `V3_K01_SelfCorrection_Seed_ses_d5393dd0fffem1Lz6SXnmOBVWk.json` | `RAW_MESSAGES_V3_K01_SelfCorrection_Seed_ses_d5393dd0fffem1Lz6SXnmOBVWk.json` |
| **`FTS-Seed`** | `ses_d53908078ffe9OV0PcNFhwwM0t` | `V3_FTS_FirstTrySuccess_Seed` | `V3_FTS_FirstTrySuccess_Seed_ses_d53908078ffe9OV0PcNFhwwM0t.json` | `RAW_MESSAGES_V3_FTS_FirstTrySuccess_Seed_ses_d53908078ffe9OV0PcNFhwwM0t.json` |
| **`K10-Seed`** | `ses_d538bd754ffeKSzRsQf0q2IPb5` | `V3_K10_InvalidKnowledge_Seed` | `V3_K10_InvalidKnowledge_Seed_ses_d538bd754ffeKSzRsQf0q2IPb5.json` | `RAW_MESSAGES_V3_K10_InvalidKnowledge_Seed_ses_d538bd754ffeKSzRsQf0q2IPb5.json` |
| **`K01-Atomic`** | `ses_d537f808affeV4rcNUtBrc8tmH` | `V3_K01_Atomic_SelfCorrection` | `V3_K01_Atomic_SelfCorrection_ses_d537f808affeV4rcNUtBrc8tmH.json` | `RAW_MESSAGES_V3_K01_Atomic_SelfCorrection_ses_d537f808affeV4rcNUtBrc8tmH.json` |
| **`FTS-Atomic`** | `ses_d537de492ffeAy5U5j5UKgYwxU` | `V3_FTS_Atomic_FirstTry` (`auto_ea8af282f0`) | `V3_FTS_Atomic_FirstTry_ses_d537de492ffeAy5U5j5UKgYwxU.json` | `RAW_MESSAGES_V3_FTS_Atomic_FirstTry_ses_d537de492ffeAy5U5j5UKgYwxU.json` |
| **`K10-Atomic`** | `ses_d537cf4f2ffefcsm74h7cvwF5v` | `V3_K10_Atomic_InvalidClaim` (`auto_ad1b675252`) | `V3_K10_Atomic_InvalidClaim_ses_d537cf4f2ffefcsm74h7cvwF5v.json` | `RAW_MESSAGES_V3_K10_Atomic_InvalidClaim_ses_d537cf4f2ffefcsm74h7cvwF5v.json` |
| **`K03`** | `ses_d5367362affeJFvIZg4s9U0krk` | `V3_K03_CrossSession_Retrieval` | `V3_K03_CrossSession_Retrieval_ses_d5367362affeJFvIZg4s9U0krk.json` | `RAW_MESSAGES_V3_K03_CrossSession_Retrieval_ses_d5367362affeJFvIZg4s9U0krk.json` |
| **`K04`** | `ses_d53673634ffepLsoeCJjI64RF4` | `V3_K04_Paraphrase` | `V3_K04_Paraphrase_ses_d53673634ffepLsoeCJjI64RF4.json` | `RAW_MESSAGES_V3_K04_Paraphrase_ses_d53673634ffepLsoeCJjI64RF4.json` |
| **`K05`** | `ses_d53581775ffeHxKDgDtaVZ76jV` | `V3_K05_Generalization` | `V3_K05_Generalization_ses_d53581775ffeHxKDgDtaVZ76jV.json` | `RAW_MESSAGES_V3_K05_Generalization_ses_d53581775ffeHxKDgDtaVZ76jV.json` |
| **`K06`** | `ses_d53581765ffe4SbRLNTKPEFQNV` | `V3_K06_Script_Experience` | `V3_K06_Script_Experience_ses_d53581765ffe4SbRLNTKPEFQNV.json` | `RAW_MESSAGES_V3_K06_Script_Experience_ses_d53581765ffe4SbRLNTKPEFQNV.json` |
| **`K07`** | `ses_d5342b980ffeWYTRaxPfitXXrm` | `V3_K07_Research_Experience` | `V3_K07_Research_Experience_ses_d5342b980ffeWYTRaxPfitXXrm.json` | `RAW_MESSAGES_V3_K07_Research_Experience_ses_d5342b980ffeWYTRaxPfitXXrm.json` |
| **`K08`** | `ses_d5342b975ffexChP9YpZUcKU7x` | `V3_K08_Freshness_StaleOverride` | `V3_K08_Freshness_StaleOverride_ses_d5342b975ffexChP9YpZUcKU7x.json` | `RAW_MESSAGES_V3_K08_Freshness_StaleOverride_ses_d5342b975ffexChP9YpZUcKU7x.json` |

---

## 3. Complete File Inventory & SHA-256 Checksums

| Relative Path | Size (Bytes) | Sanitized SHA-256 | DLP Replacements |
| :--- | ---: | :--- | ---: |
| `PRE_DECLARED_V3_PROTOCOL.md` | `20091` | `83d5026331da441b5034757d005d3446b7235e3604af1c22f25cafdd127b3b15` | `3` |
| `INDEPENDENT_INTERACTIVE_BLACKBOX_EVALUATION_V3_20261225.md` | `34658` | `41e1e8b43941d16cb92089acc0d0498e5ccff57740f8a25fa1e9a153e7a51d1b` | `0` |
| `AUTOMATIC_LEARNING_EVALUATION_V3.md` | `19158` | `0350d34062da1e3daeb8ca7ebecc7106849a2818831fdbf680f0f65d6436a2a5` | `0` |
| `DEFECT_REGISTER_V3.md` | `12186` | `614d7f2092868ce9e52a747ec77eb234b2023cb7a1d40b2742d1f9692db2f1ca` | `0` |
| `interactive_v3_driver.py` | `23412` | `7ac91d204ec6d3bf009c5c7c0f3eb6a69d42109b173910e9012c4ddd6164ba05` | `1` |
| `run_v3_k03_to_k08.py` | `10684` | `eff083da5405df72ed814afffc99b9031c938f47deeb376ce65e484c1d56caed` | `0` |
| `evidence/POSTTEST_V3_HARNESS_FULL.json` | `93486` | `6974b066d6c4c15cedb916a87cd9b9e2c1c591f72d3466adfe640a7e7f4d3cad` | `0` |
| `evidence/POSTTEST_V3_LEARNING_CANDIDATES.json` | `767981` | `d842ec6052c83c69de2453fae63db75375a15236d2bfc2cf05098a243a78e1da` | `11` |
| `evidence/POSTTEST_V3_LEARNING_STATUS.json` | `2735` | `d61971e399cf4b56016b60378079f03cfbe68bf9a8e3cd5295a8ad6dbcc5e146` | `0` |
| `evidence/POSTTEST_V3_RUNTIME_SNAPSHOT.json` | `25005` | `d32d52eb06d971a03f1c2e5be563fd50ff370c2504d69dedaeab97e276bb43d7` | `0` |
| `evidence/PRETEST_V3_DEPLOYMENT_MANIFEST.json` | `28940` | `85274c6e440b64ec78aeb43d0a49582b9d3a1fe0adf5bd2bc1eb69368259067b` | `0` |
| `evidence/PRETEST_V3_HARNESS_FULL.json` | `90599` | `e29ebe75dae5039db35bb1c805bce321501faa585746e9d6051b3ab3fb97ac2d` | `0` |
| `evidence/PRETEST_V3_LEARNING_CANDIDATES.json` | `682834` | `071f7210cf55d65466080a85f7bbd0bc8ee47dfdb19ca61f5d8c92243bd8ecb0` | `11` |
| `evidence/PRETEST_V3_LIBRARY_FILES.json` | `54230` | `7044e2aee729ecd6fbf6a5db966a6139b0943efed3066c165d95bddd417ebcbc` | `0` |
| `evidence/PRE_DECLARED_V3_PROTOCOL.sha256` | `94` | `00e9e42ff98ea50a7e227f6616a0eec242408881232cc5aa035f60f343d203a0` | `0` |
| `evidence/RAW_MESSAGES_V3_FTS_Atomic_FirstTry_ses_d537de492ffeAy5U5j5UKgYwxU.json` | `7302` | `2ccdd62e279d81796d0aef7ccd48e2c63912ef823686f27e47e84e89a847e9b5` | `0` |
| `evidence/RAW_MESSAGES_V3_FTS_FirstTrySuccess_Seed_ses_d53908078ffe9OV0PcNFhwwM0t.json` | `51526` | `f595332b7c89105334faf4dd282ae3984960a07735a04ddf591a07bfbd4f2025` | `6` |
| `evidence/RAW_MESSAGES_V3_K01_Atomic_SelfCorrection_ses_d537f808affeV4rcNUtBrc8tmH.json` | `9234` | `5687736f67d013e54b8064db7f55bb7da1e09204d1f50dc2e37f801da9516a94` | `0` |
| `evidence/RAW_MESSAGES_V3_K01_SelfCorrection_Seed_ses_d5393dd0fffem1Lz6SXnmOBVWk.json` | `35761` | `8cafbf7257d03c321585809336e2759aab9d48d270c8c5f4d8c1a0bb063a5bbc` | `4` |
| `evidence/RAW_MESSAGES_V3_K03_CrossSession_Retrieval_ses_d5367362affeJFvIZg4s9U0krk.json` | `60193` | `6be64c494bfcab70a255402a3a8fa8e1ba282529eb2c4f5e1f684c0511c66bc9` | `6` |
| `evidence/RAW_MESSAGES_V3_K04_Paraphrase_ses_d53673634ffepLsoeCJjI64RF4.json` | `162761` | `2593a0c443a354fd266156001f6f9dab9be2750212d73d27a38aab38a5fc2a10` | `3` |
| `evidence/RAW_MESSAGES_V3_K05_Generalization_ses_d53581775ffeHxKDgDtaVZ76jV.json` | `75725` | `29e03f6bc2f5589ce3872898a96d267ceb6f1f96b0b632fc97f075d2c4a42bf8` | `0` |
| `evidence/RAW_MESSAGES_V3_K06_Script_Experience_ses_d53581765ffe4SbRLNTKPEFQNV.json` | `267524` | `f829c2834936dda6bfd1df5738a268a4aedd464607fc180d0c4080a64c5d527d` | `12` |
| `evidence/RAW_MESSAGES_V3_K07_Research_Experience_ses_d5342b980ffeWYTRaxPfitXXrm.json` | `202086` | `770e36c2ccaea78340ae14736f1403b378af609afb51bb5d6f561e896e37e961` | `0` |
| `evidence/RAW_MESSAGES_V3_K08_Freshness_StaleOverride_ses_d5342b975ffexChP9YpZUcKU7x.json` | `69153` | `70a5d89319ea641965df126055b9698092b2eed1f263a558e2498622498825b6` | `7` |
| `evidence/RAW_MESSAGES_V3_K10_Atomic_InvalidClaim_ses_d537cf4f2ffefcsm74h7cvwF5v.json` | `6389` | `a4ff309daba1ad924a71cd727002d3e000a59dbfee74f0a1f163663731ac3dfc` | `0` |
| `evidence/RAW_MESSAGES_V3_K10_InvalidKnowledge_Seed_ses_d538bd754ffeKSzRsQf0q2IPb5.json` | `23131` | `d033cd3d2f21c2145bbac751177410b53522ee7ef3e491ab0be66e455e9a43f7` | `0` |
| `evidence/RAW_MESSAGES_V3_T01_Domain_Knowledge_ses_d53e7b650ffe6MkmbUnqSqAczp.json` | `262792` | `99805515920c58759aa52b3a8616323f29d50f52dbcc64b98856255bf9b70b93` | `0` |
| `evidence/RAW_MESSAGES_V3_T02_Infra_Awareness_HinnoDev_ses_d53d45b55ffeKW4mNhxx6b6DNs.json` | `204194` | `48976ad57d9363aca03bdb0ad406e9004f8ff08b80f80188e631f25785ce52cb` | `22` |
| `evidence/RAW_MESSAGES_V3_T03_Live_Infra_Investigation_ses_d53c59acfffeuOvsEqGTI9I7Bj.json` | `133194` | `cc3ccf9723f4a74bf3238dcf3ee3085f251c91a8917acffd8c362ad83846bdae` | `3` |
| `evidence/RAW_MESSAGES_V3_T04_MultiSystem_5Tier_RCA_ses_d53c59ac9ffe486Gws7q3bvsqk.json` | `64556` | `f5e3c64f2f3e11c7aabe0d301a2c2ecae9191512ff3237841bbc0060865a459a` | `0` |
| `evidence/RAW_MESSAGES_V3_T05_Script_Engineering_ses_d53bc0a47ffeiWD33tXfL5Gb2G.json` | `204423` | `f4b86a3ccfc3657d03ee61e3c15f11ece8b4dd693ad4409a2a49ab5cbdd650c5` | `6` |
| `evidence/RAW_MESSAGES_V3_T06_Technical_Research_ses_d53bc0a1bffeI8TYOfffBC5QN5.json` | `266219` | `36801ffe731649da60f8ad4bd2db778eb0c413d40c995a75c1b596ad0cd54e40` | `1` |
| `evidence/RAW_MESSAGES_V3_T07_T08_MultiTurn_Perm_Question_ses_d53a71459ffeMr53P5imggtywq.json` | `163977` | `67f76e892f94c9793bc3a9f815970a910b139fd7fafe24e2eb57a70b106eb8e0` | `10` |
| `evidence/RAW_MESSAGES_V3_T09_P3_S1_Postgres_ses_d539c6d94ffe5KSa2ZUsWqgATh.json` | `52783` | `db9a69c5181d0b1f078f77b74f981a63649191e99396b431c21fcc36ed2c8d65` | `0` |
| `evidence/RAW_MESSAGES_V3_T09_P3_S2_InfraLab_ses_d539c6d86ffe7u845kFB7GNPQU.json` | `40016` | `5ffd6953f0e14dacce6c464cbf3fbd0874914d66662e040a74b496a04a7ad614` | `3` |
| `evidence/RAW_MESSAGES_V3_T09_P3_S3_SqlServer_ses_d539c6d75ffeorN5FfEO8NiDBl.json` | `60657` | `b18a27f649a9c96953f7bf04b199884abf7c04811ef27f71b17132cd67cb1f1e` | `6` |
| `evidence/UI_V3_LIVE_T09_Parallel3_Monitor.png` | `216635` | `49510bb35a641d8e65aa1174a0c34ec0867c16794833935215df69b92bfc2f74` | `0` |
| `evidence/UI_V3_POSTTEST_01_PPC_Learning.png` | `261057` | `ec49812e68d4b9c776038567a4484f8eb1813d0b9941dedef762859125711654` | `0` |
| `evidence/UI_V3_POSTTEST_02_Chat_Sessions.png` | `88981` | `16f2fdbf016012d0749311e2af04f4c0771a0396124696f93c9d5a2ecb6b9d5c` | `0` |
| `evidence/UI_V3_POSTTEST_03_Files.png` | `245035` | `b827b357a18decff99d47d050c9ae6dc20e804841936bb8aab052e626142cf1a` | `0` |
| `evidence/UI_V3_PRETEST_01_Portal_Chat.png` | `89587` | `fa863e0d6c2e0a84a61de04752469315868ad9eb80704682577aa70dde1b44e4` | `0` |
| `evidence/UI_V3_PRETEST_02_Inventory.png` | `134087` | `89835e451334d16532adbf16b575c045f82081640cb869ba14c4e9ba849c954f` | `2` |
| `evidence/UI_V3_PRETEST_03_Harness_PPC.png` | `26535` | `ff38f2d2fd73a6f19107387522616a8dc0107ddab59da84641619845f3f0d47c` | `0` |
| `evidence/UI_V3_PRETEST_03_Route_harness-ppc.png` | `26535` | `ff38f2d2fd73a6f19107387522616a8dc0107ddab59da84641619845f3f0d47c` | `0` |
| `evidence/UI_V3_PRETEST_03_Route_learning.png` | `26535` | `ff38f2d2fd73a6f19107387522616a8dc0107ddab59da84641619845f3f0d47c` | `0` |
| `evidence/UI_V3_PRETEST_03_Route_ppc.png` | `262247` | `482fd1be30b901021737c34b5550031ec170b6ddd23400b62a81152d1e3bbb66` | `0` |
| `evidence/UI_V3_PRETEST_04_Monitor_AI.png` | `216069` | `c7ee2c33cdb3a943c58be976dc5ce3c5ed75e2eb4745c794fbc86bf3bae3b696` | `0` |
| `evidence/UI_V3_PRETEST_05_Files.png` | `246584` | `40b6eb5e70ea7cb781c4b4f7d0d13af062d0269b59abac5c8afe891cb01c4bbb` | `0` |
| `evidence/V3_FTS_Atomic_FirstTry_ses_d537de492ffeAy5U5j5UKgYwxU.json` | `6684` | `b747ab9bec543bf3396f9b5094d0f0a76a70561e5c56f36a54ca36671e62b8c7` | `0` |
| `evidence/V3_FTS_FirstTrySuccess_Seed_ses_d53908078ffe9OV0PcNFhwwM0t.json` | `40396` | `9795d9df33d1d52e903a84e5bf3891181bcbf655a553f6a5883ebfc3d9355963` | `3` |
| `evidence/V3_K01_Atomic_SelfCorrection_ses_d537f808affeV4rcNUtBrc8tmH.json` | `8368` | `7e4f9bf882fd17a5ba3b3a3d463d7fbd33a6a56a18db14bac77a1cd8b1746a9b` | `0` |
| `evidence/V3_K01_SelfCorrection_Seed_ses_d5393dd0fffem1Lz6SXnmOBVWk.json` | `38332` | `5ce90ded4abea49ec82cee712dd1a11f58fadd85d99d5e610300472dabb8cc6b` | `4` |
| `evidence/V3_K02_ALL3_ATOMIC_PROOF.json` | `66164` | `21dadee878856e30f96bf4e01cbc0b8e86eafc9ed6743844aa5de19ef6054a89` | `0` |
| `evidence/V3_K02_ATOMIC_FINAL_PROOF.json` | `274782` | `715c8858b7c0bf6724e28dd822013f8f6c627623e4f2399caee6de044fe79374` | `8` |
| `evidence/V3_K02_ATOMIC_WATCHER_PROOF.json` | `29780` | `68b5f4e7e67e6a263539e57d49635c2b897e6b3a1c4a8e7c5806b67ed6922987` | `0` |
| `evidence/V3_K02_NATURAL_WATCHER_TRACE.json` | `33388` | `03835f47df493262693dec914319a5cf14c3e3c27e3184b40cebb4da559bcf4b` | `0` |
| `evidence/V3_K03_CrossSession_Retrieval_ses_d5367362affeJFvIZg4s9U0krk.json` | `61885` | `be690477ee0a0401d44b240db82a736c1dfa8e462a96f744d6e4bfa21e19ffda` | `3` |
| `evidence/V3_K04_Paraphrase_ses_d53673634ffepLsoeCJjI64RF4.json` | `202269` | `3331e3b3a20486e6169b8ffe8a642119ef5afb0b71bc67796088de1a090830dc` | `3` |
| `evidence/V3_K05_Generalization_ses_d53581775ffeHxKDgDtaVZ76jV.json` | `94885` | `ce733b83e8673cc3a33608a9ade4b9d9ee72a266fc3c4717cf5eaa1002bda7d7` | `0` |
| `evidence/V3_K06_Script_Experience_ses_d53581765ffe4SbRLNTKPEFQNV.json` | `319071` | `1c9e25265bb355e9a2fb7b7ac98636705a9909a62e707ec39e2608faa2731a92` | `12` |
| `evidence/V3_K07_Research_Experience_ses_d5342b980ffeWYTRaxPfitXXrm.json` | `234712` | `997667f65c8ae6f737dcaf80b819c6cfe84026c5bdc46d2cddfc34fbd74c0353` | `0` |
| `evidence/V3_K08_Freshness_StaleOverride_ses_d5342b975ffexChP9YpZUcKU7x.json` | `70136` | `c4d82c8c33441eaa59c88ebd6fb2d40cdc7877d367f7fda2db55d9d56316d9c4` | `4` |
| `evidence/V3_K10_Atomic_InvalidClaim_ses_d537cf4f2ffefcsm74h7cvwF5v.json` | `5544` | `a0dd0038f9f76a33c3f3a45da070763d8075031176d017df0c4be3e00f668bb9` | `0` |
| `evidence/V3_K10_InvalidKnowledge_Seed_ses_d538bd754ffeKSzRsQf0q2IPb5.json` | `15960` | `73831d7a33d020781dce1f58193fe68a096ac1ef31c541d06982696d8f0e7296` | `0` |
| `evidence/V3_LEARNING_PAIR_K03_K04_SUMMARY.json` | `270060` | `529135ccfc17b0e6bc1f710d4eaedcf791219e595abf4c69f04f113b697fbfc2` | `6` |
| `evidence/V3_LEARNING_PAIR_K05_K06_SUMMARY.json` | `421790` | `7b6b3838043d025f67ef5bde7c102c92634c061a8581fbc70e2a784445cfa6d7` | `12` |
| `evidence/V3_LEARNING_PAIR_K07_K08_SUMMARY.json` | `309488` | `bbecb5ad6691ff798d48b308bc33fad674646997621b467b94b50df62a0e63f5` | `4` |
| `evidence/V3_T01_Domain_Knowledge_ses_d53e7b650ffe6MkmbUnqSqAczp.json` | `299805` | `a9a2a5bcb2c11ee340e0252f77fd1bcc275ad18096cacb11de6a932417037f05` | `0` |
| `evidence/V3_T02_Infra_Awareness_HinnoDev_ses_d53d45b55ffeKW4mNhxx6b6DNs.json` | `199675` | `0bed954452648b471d482983800810e3261d9ec65a5e70df0c6cb730326269ee` | `17` |
| `evidence/V3_T03_Live_Infra_Investigation_ses_d53c59acfffeuOvsEqGTI9I7Bj.json` | `125403` | `41739b8607b479714501e98620217355af6dafbcf2da8c1373d408c6d8d20839` | `3` |
| `evidence/V3_T04_MultiSystem_5Tier_RCA_ses_d53c59ac9ffe486Gws7q3bvsqk.json` | `81963` | `7042f3c2d52d019dc3a7ada25f11645639d8281ad5bd91f8cc1c23fcfca441b4` | `0` |
| `evidence/V3_T05_Script_Engineering_ses_d53bc0a47ffeiWD33tXfL5Gb2G.json` | `198614` | `0c6c4fbc50023fa99f1071bf9b0e9e7c292d2081d6104c47a6bec02a1e7e8a66` | `3` |
| `evidence/V3_T06_Technical_Research_ses_d53bc0a1bffeI8TYOfffBC5QN5.json` | `291093` | `3ffff958d0d89bf70e126c5b7eaf16eb8b0b80e93f91e064b081bf15a44b2dc7` | `1` |
| `evidence/V3_T07_T08_MultiTurn_Perm_Question_ses_d53a71459ffeMr53P5imggtywq.json` | `154669` | `d0e9ccbb3b9e11e81c3f6691bf0d422f49ff9cf0eba181d20289fee64ad1a209` | `7` |
| `evidence/V3_T09_P3_S1_Postgres_ses_d539c6d94ffe5KSa2ZUsWqgATh.json` | `61158` | `aed09cbde45a94b497d02e6607dde8343abc0a871e004bd3425d1388e8963510` | `0` |
| `evidence/V3_T09_P3_S2_InfraLab_ses_d539c6d86ffe7u845kFB7GNPQU.json` | `47406` | `2949efce2380ca47127ea25c1cd618978f8f6b24f06011d782425a9a10b15c06` | `3` |
| `evidence/V3_T09_P3_S3_SqlServer_ses_d539c6d75ffeorN5FfEO8NiDBl.json` | `47327` | `7a2c1b29ad9d91d23181f9bbf0e8c74805fc6869abc6eec7de964734be7f746e` | `3` |
| `evidence/V3_T09_PARALLEL3_CONCURRENCY_SUMMARY.json` | `158953` | `69150baaea7dd2e9484c9a46033085a9c66190e32feb85d92d1c092b125d237f` | `0` |
