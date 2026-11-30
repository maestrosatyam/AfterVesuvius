# File provenance

Files in this repository that differ from the copy of the same file that was used when a recorded run was made, or that were received from elsewhere with small changes. Hashes are SHA-256.

## Files whose published form differs from the form used in the recorded runs

The recorded run logs (files under `runs/` and `recipes/m7_surface/repeat_run/record/`) keep the hashes of the files as they were when each run was made. The checker `scripts/verify_numbers.py` compares those recorded hashes with the third column below.

| File | sha256 (published) | sha256 (form used in the run) | What differs |
|---|---|---|---|
| netbudget/example_usage.py | `cf0caf37203531401cafa397f1303ec119e9e66fef72c72837f00df40a6d508d` | `59ea22f1ce0f609d01060e7e3071355364c55e15aed9414287632ddea7610288` | labels renamed (names of runs, arms, environment variables and files) |
| netbudget/netbudget_suite.py | `9e3771197c7a1a7e2e2fc795f5fa6950cc3f003fc380ec68a9fabc402e715d2e` | `d7b247f8b78a65543ee0c3e0ac7752fbef8c4300bce3f30d1e292d4c53644b4e` | labels renamed (names of runs, arms, environment variables and files) |
| netbudget/netbudget_v21.py | `cef9cd1ddc5c57d9947dcd92a13c8f833b91f895487a3c56adb966698d92a311` | `e4494d878040e3aa836e9d352cce3f2824e41dcff7cf1fe518aeb869b5fad8bb` | labels renamed (names of runs, arms, environment variables and files) |
| netbudget/run_tests.py | `85ce0e7e7c6eb7930ef263e91f3de9cd7e43a427255d1d5927c2a50b376ae86c` | `5a2dd08d350ea78a7400fab26e49c6fadea5d5122fd0c2ff9dd616156833ee7b` | labels renamed (names of runs, arms, environment variables and files) |
| netbudget/worked_example.py | `9f3773873a564c486998cdbe79b294ff14e629340ab1fe1ce06df9f6735294f2` | `528bc9f296a8cd2ef530035567f6b98c981de4fe6f77551587e5db5b50d320d3` | labels renamed (names of runs, arms, environment variables and files) |
| pitfalls/grid_completeness_check.py | `794de0761694920abfaf08c7390512c31d54a1ac9c1ec1251058c0a69241df15` | `ce24e190ddc16b66463a99397003d18c44e32818180341557bb3223c7f9441c0` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/code/make_numbers.py | `d717dba888330c8eb1cdb479b527d2c0fa9d90e3703311d5d1c954b3f6219ec0` | `516734ab069bc774499eb169b1a786d3f20e2b583e3d156a38d6b6810ea03a37` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/code/run_initial_reproduction_v3.py | `c013c640ae2aacdb7029acd2ae4b909e4b10600102ec59498e7af956538e27e8` | `7a25bb5c3dc7fb0e93d5bce06d77c73911954b53c147be743295d27768187467` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/BREADTH_RUN_MANIFEST.json | `736f2ad86dc518628e84a9e5bbf660eb0b7ca1c110a504771d94a5405f1b6bd7` | `b60512fb993fc1870b728cbac974d6e5f5f9e263c098991b874c4801a17ceefc` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/REPEAT_RUN_MANIFEST.json | `7c09fa444f8498da68212ea7fe3a7a498eb194770b6d152fa4c28a9cf43c3f97` | `2aae9439d4fd73a6311f53d12e6be52dc76a570521b6cfa5180f7a7fded3a967` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/dry_test_breadth_run.py | `8807325a6ffdbb903876459714ecd304b41fe554b1c268e8cf20b85495d40e3c` | `6bf6b9358e50dce65eef0effb9780ee764df53e4e74ce4d82e7e27124da455fc` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/dry_test_repeat_run.py | `736e6311acd8030b858e0c7e1d3823502676e6b133d15eb9f4997ec07d43e2c2` | `a439f3053fc3929f95620c5456d2266ba38bffe297a195081dd9d466396af588` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/inputs/initial_run_result.json | `7a4b8230155f14a6630349cbcb5a2d2146867a868a6fafb7a73d5cd5abc4f65b` | `cf5b0a8d0384b26c6afdd0dee8d91d40749e867dc4334c43bac344d616431891` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/launch_breadth_run.py | `34e34213c6863f928bba938e6333b16fd507b2939a17a18e21eb54c1fcab504a` | `4d4dc28c771f0284bc4e41a7f0373053fdab4fe6df151428d15b92200f6d833b` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/launch_repeat_run.py | `e507f7d2d045c17e4f45778ee6fd0ab28e058fc24a29897f5118fe0a99b47228` | `4ada83d524a77bb2bf0fa360a1bbc62587dd4fb310eff2f7cc8d4d4d19bfeadc` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/ledger/netbudget_suite.py | `9e3771197c7a1a7e2e2fc795f5fa6950cc3f003fc380ec68a9fabc402e715d2e` | `d7b247f8b78a65543ee0c3e0ac7752fbef8c4300bce3f30d1e292d4c53644b4e` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/ledger/netbudget_v21.py | `cef9cd1ddc5c57d9947dcd92a13c8f833b91f895487a3c56adb966698d92a311` | `e4494d878040e3aa836e9d352cce3f2824e41dcff7cf1fe518aeb869b5fad8bb` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/ledger/netbudget_v21_test.py | `d671a8a794eef6fa9956a56106333a797d04bd33b88fccece4570e3d14251ca8` | `a19d7aac9a04ae1142f09172c10b28aea79cf708bd9a00814909d72e2a46cd51` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/reproduce_breadth_run.py | `1c373e37f79aa37403c7590d1c680ec02dc3f23647e04905e9264165fb77ee74` | `ae1acb219f12f1959fb5f7651868f03f8a19f320ea566239251052ced518fbbf` | labels renamed (names of runs, arms, environment variables and files) |
| recipes/m7_surface/repeat_run/repro/reproduce_repeat_run.py | `3ba7d6809802be5214e728adc596f5cd05d679b7f42c5697314d2c721d1084f3` | `5ef4af64dc067767dbd1eb0a6c2bf40dfdee5b39801889d4dcccc3ffc813b3f0` | labels renamed (names of runs, arms, environment variables and files) |
| scripts/verify_numbers.py | `16042f1e536823096501970ee02c55a91ba6a725e8d46db1f7f15da3f277b9ff` | `2581a65f5de8dcb26fa197afa1e9d04c3799d2a41a3cbfbf8313e8a295daf638` | labels renamed (names of runs, arms, environment variables and files) |
| tools/preflight_bytes.py | `98b09960b6d2d5e53dff89e5b4de8d361bc45974ea9160e1c194aa32c5fe672b` | `12f3f7080d0e5be455d1e2310e44e02fb27ce8475b80bf5497e7f57043a43183` | labels renamed (names of runs, arms, environment variables and files) |
| tools/validation/validate_preflight.py | `8eff600f790610d5a3aaab739ca231a60981e4b284257d876f147dbaef1149ed` | `ea2d4f4f090918f1100c776a5def28d5ac7fc77e71dbf7d6d942f21e4fd74f00` | labels renamed (names of runs, arms, environment variables and files) |

## Files copied with small changes from the form they were received in

| File | What differs |
|---|---|
| netbudget/netbudget_v21.py, netbudget_suite.py, rx_backstop.py (and the copies under recipes/m7_surface/repeat_run/repro/ledger/) | comment and docstring lines, relative paths |
| pitfalls/tracer_pitfalls_demo.py | licence header, relative paths |
| runs/initial_run_attempt1/run_attempt1.log | two phrases in the first person reworded |
| runs/netbudget/first_real_run.json | one folder name inside a recorded path replaced |
| pitfalls/P1_grids/after.log | one phrase reworded |
| recipes/m7_surface/code/run_initial_reproduction_v3.py | docstring and comment lines |
| pitfalls/grid_completeness_check.py | usage line, report of a missing direction folder, exit status 1 when a slice file is missing (superseded by tools/grid_doctor.py) |
| runs/pitfalls/*.json, runs/tracer_demos/*.json, runs/figures/run_log.json | absolute paths replaced by relative or generic ones |
| tools/validation/validate_preflight.py | kit-relative paths |
| tools/validation/real_result.json | local paths replaced by generic ones |
| recipes/m7_surface/repeat_run/breadth_run_rules.md | one status line removed, labels renamed, wording of the sentences on timing and on reading the probe file changed |
| recipes/m7_surface/repeat_run/repro/dry_test_repeat_run.py, dry_test_breadth_run.py | path patterns written in pieces, labels renamed; corrected after the recorded dry run: the keyword names of the arm keys in the fixtures and the expected reader-hash prefix. The dry tests were then run on the files of this repository; the shipped outputs (`dry_repeat_run_console.log`, `dry_breadth_run_console.log`, `dry_result_repeat_run.json`, `dry_result_breadth_run.json`, listed below) are those runs, unedited |

## Recorded files whose labels were renamed

43 recorded files had labels renamed. Numbers, hashes of data files and timestamps are unchanged; the before and after hashes of each file are in the table.

Run names, arm names, key names (for example the six Dice keys), ledger names and file names inside these recorded files were renamed in the same way as in the code; the numbers, hashes of data files and timestamps are as recorded.

| File | sha256 (published) | sha256 (before renaming) |
|---|---|---|
| pitfalls/P1_grids/after.log | `02ae2d4ddb395834aed2c8b4accedf75401d81bc6e22011b967300ef5defd2c5` | `6442510be855d4448636ec30216788349486654b77d2af696bef9974642f811e` |
| pitfalls/P1_grids/before.log | `cb074a61c78820410d5e7a8e55854a8e7b50614b1d0a5ff289a893404f5dad17` | `c49923ae0897a6491a85634733a7c48297caded240e56b16c29759cf8f5ac7c3` |
| recipes/m7_surface/repeat_run/record/breadth_probe/launch_report.json | `44444708cb8131680ddada5a42baa4537175a5caa778422343da438f72e5ecbf` | `f24fd5d6785092c19bb7d39094c47ad6eeacdcc5427476d400b119a9e44c7d06` |
| recipes/m7_surface/repeat_run/record/breadth_probe/net_ledger_breadth_probe.json | `93de06009e6cd5762b426c9d9146e18d13f8ca27b819c57ceda2bb55b4d1775c` | `7fd0ec80ded8c9350b54d2a1a59f8cbd99db2d8739698a74b766f44c412a6983` |
| recipes/m7_surface/repeat_run/record/breadth_probe/observed.json | `73e31dd98ce5f35da44c674a7604b6d2d488d21d2e0a30276311668a395b2d0a` | `a4cd4b0557b1f6a0d51b1e2b0a4285b2ef873387d08e0cbc32ff565a895dcf63` |
| recipes/m7_surface/repeat_run/record/breadth_probe/rx_backstop_report.json | `3de67e4c39ba155f4ba698592e1baf1222a0fa587e7c83ecbea324576445ebc1` | `f4b0ec8f169ac8e5b18db97054ccf22672ce20884dfe5161eafca824662de1f1` |
| recipes/m7_surface/repeat_run/record/breadth_run/expected_candidate.json | `84d8831572c3c12f9ed3adfd7514a2bef497faac5149f3f370454b2b0951df41` | `b3d987b02a50c54163f02a5e35474672d0026d0b962c0b043a2a423ef4fbd61f` |
| recipes/m7_surface/repeat_run/record/breadth_run/launch_report.json | `4f78816a9bed2ad994cad0b7abfd06bf695518a4c0f4cc19bdf3a6e90c1c3f48` | `b50f169ffb8f75521d16694c5c3e391ee7ab66203f1e561e5d63fd891d677aa7` |
| recipes/m7_surface/repeat_run/record/breadth_run/net_ledger_breadth_run.json | `8da6f11a91394e9fb2063a58be83e24356c4e9ddbe38c242d678aab5dc184378` | `8826d8853e68e307f74043021bbf56ff467f87d04cd3455da2bfebb426780090` |
| recipes/m7_surface/repeat_run/record/breadth_run/observed.json | `c6a761096591a42cfe603b5f3e0eb8b653b2bcc98e3f927cb936627564fb8fea` | `47d71eee8b5aa32c65ee76b4ffb8047629a0fde4c4d091a1e9c0fe9c890a2933` |
| recipes/m7_surface/repeat_run/record/breadth_run/rx_backstop_report.json | `0aa68709204aa6a8f03514409e9587800f20028866e5df207bfbc79f8132a946` | `fe38420f4c88bfdb62246b41832435ddd605e6da92c2e7506dc64970904332d0` |
| recipes/m7_surface/repeat_run/record/full/expected_candidate.json | `3f563d45d2e0dc10fcceb702c896ce885c956d9222bbcb97388c7ba60c5511f4` | `fcc4ee0675fe9045a5914935f7b265a39f3fd19f4a9874d27a49c4b74e4bcd59` |
| recipes/m7_surface/repeat_run/record/full/launch_report.json | `ff201f0fed6e111ee7547439d7d493b2d9b9f278eacaafee0e91d142ba13ce53` | `c651128c530eaf2481bc6a383b237af2e49e2f8606e5d197dcb96d2ac9974f20` |
| recipes/m7_surface/repeat_run/record/full/net_ledger_repeat_run.json | `4b844bc30f40e50753e0d44bda0387891e9ff1c0ef81e726f6150cd0f24307b3` | `ebe30abfdec645e7ba8ab44ca4d59e9c91ea60e641ab0db2d4b50654715724f7` |
| recipes/m7_surface/repeat_run/record/full/observed.json | `6b4af6fe85e6f266e95d148c3726c126ad2aaf92b68a4d1ede81bc8fbdf35630` | `4c804ed3283baebf671066d8b1bb5e2e11b3580943eb7dd066641629f833db4a` |
| recipes/m7_surface/repeat_run/record/full/rx_backstop_report.json | `a9badab703930e150f94f08fc5e78e35313dc158c7eb86559887d81ba37f0713` | `2b8cd9dd5e553cca9b034636fadd5b406f005369eb13e0aacc647dd5c069d400` |
| recipes/m7_surface/repeat_run/record/full_shipped/expected_candidate.json | `3f563d45d2e0dc10fcceb702c896ce885c956d9222bbcb97388c7ba60c5511f4` | `fcc4ee0675fe9045a5914935f7b265a39f3fd19f4a9874d27a49c4b74e4bcd59` |
| recipes/m7_surface/repeat_run/record/full_shipped/launch_report.json | `5efe5b55c0da65143ddb3eb601dadfa6e981301e6ee7bb500a9a9c3d99f6172c` | `97d8388b3103013f9de4e391ed4412663a752faa5303bb8841c1ecd8d1b0bb67` |
| recipes/m7_surface/repeat_run/record/full_shipped/net_ledger_repeat_run.json | `657598abedd7abcdec05f8f409c850d73fafc0263540ab68548e81c0a11a3b78` | `20861c97b75402bd68382dd6646e50817cde9083c8726579fc789ca66971ca2a` |
| recipes/m7_surface/repeat_run/record/full_shipped/observed.json | `5f9d280b413452adc56685c261f16961c15f9b6fac0a71d9714fed3c5aad1bd5` | `6b3765136cb9acfc260333ad728f79ae62556c8c9e2305b11e6a8a789f0daa17` |
| recipes/m7_surface/repeat_run/record/full_shipped/rx_backstop_report.json | `2e53fe319a02c38fb56600f0a2a1142e8ead0205a7ba1b8fcca7ba84ccbb0198` | `6b5cd93ff30c96f177ee71c7e4cc59a2fefa1c09b58adba058eb3af09a7617a4` |
| recipes/m7_surface/repeat_run/record/quick/expected_candidate.json | `7bf009a1cf18c4947e9d4ff1f0819db1b559dc8ebd562121d488d7a6d61eef94` | `7342fc10258fb15cc68de7908df83c144f90fbcaf9656de1d9eaf00b649efb76` |
| recipes/m7_surface/repeat_run/record/quick/launch_report.json | `00528f982de4c013714e007a34079610871406b946dc2d57a3e38a87da0a0323` | `503ae9ba6a7c5ba0d291bcde2099ebb4c0bbe305cd809cf1181640ffbf85cb46` |
| recipes/m7_surface/repeat_run/record/quick/net_ledger_repeat_run.json | `0d95d11af2b26df69d4cb90b3c2a7df85d837f39ceeb04149d7bb39b1baf46a5` | `ad81584a1d725a9dfc3045f809951c76e1deeefd8b3ac0f1ae1ab98042ad8254` |
| recipes/m7_surface/repeat_run/record/quick/observed.json | `d6a8dfa0a4594848a3247673b64dc34a9aaaf2ba2721338bd1827e748e9c2c37` | `bbdeb42fe43003f48fbeaa7c9cd0de18159d5f9b51bd8d4bd549e94a6bec0364` |
| recipes/m7_surface/repeat_run/record/quick/rx_backstop_report.json | `2f979f15ed8fb80554f5b42ea16458c8448facee3d55b9b77e59a1ff2a964974` | `55bae6db5b7b5eb00c589734aa40a123c774ea1ae0a18aca7cfa2554a86a6e82` |
| recipes/m7_surface/repeat_run/record/quick_shipped/expected_candidate.json | `7bf009a1cf18c4947e9d4ff1f0819db1b559dc8ebd562121d488d7a6d61eef94` | `7342fc10258fb15cc68de7908df83c144f90fbcaf9656de1d9eaf00b649efb76` |
| recipes/m7_surface/repeat_run/record/quick_shipped/launch_report.json | `b20c81bbd62d2d611f8e5f2348f400f8875128c85471ea85a9188822a6c7ea18` | `17c9bb962df06497bedb3f38fe34069752df3794b73ed24641cefe1a8c99cb75` |
| recipes/m7_surface/repeat_run/record/quick_shipped/net_ledger_repeat_run.json | `56d47e02220bdf93cedc273236c7601a638ad3f13bd902ed6ea0d8c82b4f1ff5` | `0ca027b8ccaab14989114972af136d2d56309a577967cbce1dbc5c9c19a76127` |
| recipes/m7_surface/repeat_run/record/quick_shipped/observed.json | `e2020d116a8a96622783c057bfcbbffa8df5145a1d3b8f8c4814178909b2517f` | `c961087d04542786f62c031f83cae53c58e39c227b31e5299911ba1acba079d1` |
| recipes/m7_surface/repeat_run/record/quick_shipped/rx_backstop_report.json | `9ec0d0ccad8732cd50f99f631b80390f5cd2cfc06d4fd814c2ab20e335a4c8a2` | `a6e3cf72d8801fd9993f6907c4cb3bb6e7d60965fb07d1fa4f277c842f707809` |
| runs/figures/run_log.json | `e6d5a90cf2583e4ae13bc407861544c0a3d6f6df25c4bac5876d113b3983dd2f` | `8a86cb73d9b424d649c04014363f2b7f4aa99cad181346b445b6a974ab89a51f` |
| runs/initial_run_attempt1/run_attempt1.log | `39f671def3837b4fd404b6748c40fcc98cb5a8e206cd22eb2499359935bf96b4` | `fea8368583bd76cc0a32ac64ab5aa279af47e4b2afcc4d6827b7048434572869` |
| runs/initial_run_attempt3/result.json | `7a4b8230155f14a6630349cbcb5a2d2146867a868a6fafb7a73d5cd5abc4f65b` | `cf5b0a8d0384b26c6afdd0dee8d91d40749e867dc4334c43bac344d616431891` |
| runs/initial_run_attempt3/run.log | `669e26b82d14716640f88434e4d7e08e1ba620446e9a6d64f42201056ac37e38` | `489e7641e0b164ffd99ea9dff6c25d2c3b8018f5e754be5ef1d6bb0564bc7f20` |
| runs/netbudget/first_real_run.json | `4179210b0c57f69f2ccbd23bfcde69ba701b55a922eba1a3d61ad029c0e645a7` | `4f80fa6a629115668b4487013c46956b972d05ad26dd80eb31196d54372901a0` |
| runs/netbudget/v21_test.json | `d29b9ea3c20afe7e3e72abd312d23b6207aeba7a4b25753aaf93c6c47fe59a67` | `a74913af0afb96a78e84343ba97200221f3bf1c876e6b0681977661a8b9573fb` |
| runs/netbudget_clean_machine/clean_machine_log.txt | `b53704ecf790ecbcc458f6f1c5b49b86d3c9b91b57882a2ddd40007865e98e52` | `8e68616f7f58603c85864990b1719e9753aac37590f122e2b8e0cb8c3c1551f0` |
| runs/pitfalls/grid_download_manifest_with_grids.json | `20034e8451b67f3bad00dbc91f90581f7135300b75b4264a11e185b0c2a54431` | `632ec70a433d67cee2754866e5f699989642d547eaacd498ce6d423f19567c48` |
| runs/pitfalls/grid_download_manifest_without_grids.json | `a063d28bb876ced3c1d5dfda17b93413bf7ebabb66ff99d086b9a50a46af5cd9` | `3ddf3921b4afa26993945a78b86fe4bf30a26d766fa93f6e58830d17cbd78ec8` |
| runs/pitfalls/grid_download_with_grids_report.json | `0a6a5e08f5edbd81bce21325037cd48d4a851c73eea5cfb9be88d202bf6ac06e` | `29851a4283a7606fc8a5d862a8583129bbbf82933c91c24699cda7015324ad89` |
| runs/pitfalls/grid_download_without_grids_report.json | `58608c25fbb61b10d0696376f2d505f91b5410bffde22b2892e22487f7c6a71a` | `c9976b779a397519d0fc6f650e610481f26340a725ad77c8a0035573f8ca3c0b` |
| runs/tracer_demos/tracer_demos.json | `f7327824f878bb0c58d7ecefc7e74e9c4c058739b57d6d370b11474141ba9cd0` | `7870ab52f0ea95acdd9fa5367904822ef04f43022e5bf1a0f24d3dab8faec159` |

Files added after the build (outputs of the dry tests on the files of this repository, byte-identical to what the tests wrote; the console logs have two header comment lines and one trailer line added by the runner):

| File | sha256 |
|---|---|
| recipes/m7_surface/repeat_run/repro/dry_repeat_run_console.log | `41c3cc243d0b7b020e154030722dffe6d2aca10ecfeeedf66321732fb78e8ae5` |
| recipes/m7_surface/repeat_run/repro/dry_breadth_run_console.log | `17217e72c7b147d7e677e2f73468e04f84cf5ab1a3acda2f9b05bac66374b78f` |
| recipes/m7_surface/repeat_run/repro/dry_result_repeat_run.json | `d134a6434e27e1cb70073c220ea61b845b64899a7b516f7b9497f78c7d411db6` |
| recipes/m7_surface/repeat_run/repro/dry_result_breadth_run.json | `9b9cde2595027bd31e121d31d4da81a932d6235bb4791ebf71da6da94e3781da` |

Particular changes inside recorded files:

| File | What changed |
|---|---|
| results/numbers.json | values of `run_a1` and `run_a2`: the run name replaced by the path `runs/initial_run_attempt3/result.json` |
| runs/figures/run_log.json | value of the field `run_id` (a run name) replaced by the words `the figure run`; nothing else |
| runs/netbudget/first_real_run.json | the option naming the ledger renamed to `--ledger-name` in the recorded command line; the folder name `held_copy` to `local_copy` in a recorded path; the same renames inside the stored child output |
| runs/tracer_demos/tracer_demos.json | the tool path `<root>/build/vc/bin/vc_grow_seg_from_seed` to `$BUILD_DIR/bin/vc_grow_seg_from_seed` |
| recipes/m7_surface/repeat_run/record/*/launch_report.json (field `child_stdout_tail` and the recorded command lines) | run and output-folder names, ledger names, option values of `--arms` and the arm keys renamed as in the code |

