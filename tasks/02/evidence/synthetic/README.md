# Room 02 合成输入（仅合成文本，不含任何真实研究资料）

本目录由 `make_synthetic.py` 生成，仅用于 02-A / 02-B / 02-C 的合成例与冲突例。
内容全部是人工编造的模型字段文本，不来自任何真实方案、CRF 或项目数据。

## 生成命令（在 `room2` 根目录执行）

```powershell
.\.venv\Scripts\python.exe tasks\02\evidence\synthetic\make_synthetic.py
```

脚本仅使用 `python-docx` 的 `Document()` 逐段写入下表文本；每次重新生成的内容一致，
但 DOCX 压缩包内的时间戳可能不同，因此重新生成后 SHA256 可能变化，复现请以文本内容为准。

## 文件、内容与预期（SHA256 为本次实测所用的生成结果）

| 文件 | 段落原文 | 预期卡片/行为 | SHA256 |
|---|---|---|---|
| `合成-缺单位与缺选项.docx` | `体重 ___`；`是否用药 □是 □` | 生成两张待审卡片：**单位缺失：体重**（原文无数值单位，只能人工修订或暂缓，系统不猜填单位）；**选项不明：是否用药**（第 2 个选项框为空，只能人工补全选项并选择单选/多选，或暂缓，不猜填缺失选项）；初始指标 2/0/0 | `841042c8b8c529eb451aca70354cd3f5b0f9ae64b8453b538413367db36b8ad4` |
| `合成-冲突A-体重kg.docx` | `体重：___ kg` | 与 B 组成同名冲突（单位不一致）：并排展示 `kg` 与 `cm`，说明原因并阻止归并 | `9ee8469487c9bcba63a5fed5e1d497d24bc30191e565e256b9c19470077c5bb6` |
| `合成-冲突B-体重cm.docx` | `体重：___ cm` | 同上 | `2403ad632a9515481f3626b393d318cf984bbf95441deb5d6ded16afebfa6bf0` |
| `合成-冲突C-是否用药单选.docx` | `是否用药：○是 ○否` | 与 D 组成同名冲突（类型不一致：单选 vs 多选），阻止归并 | `6dab7d67ad63b19a2f4fa94ec1a67313bea89e0e2cd4d48fd463c7a7f5dc324f` |
| `合成-冲突D-是否用药多选.docx` | `是否用药：□是 □否` | 同上 | `3b84d503da78b7888e37c769a9ce422299eea6aa7db81bbc0db0f4bf36ac0796` |
| `合成-冲突E-状态A.docx` | `状态：○是 ○否` | 与 F 组成同名冲突（选项不一致：`是/否` vs `是/可能`），阻止归并 | `310bf0f8c5f5097200ba82f3d0305f059eea03b98ccd9b171a56f04d46279bb9` |
| `合成-冲突F-状态B.docx` | `状态：○是 ○可能` | 同上 | `2137e43475d91370fc1b5276b7c9e75fdd2652274ec611163360b22d4be9c623` |

公开样例（UAT-01，未修改，仅只读上传）：

| 文件 | SHA256 |
|---|---|
| `UAT-01/A-Matrix.docx` | `4464fbea1478385476cf52a0f6878930d7003d97d11cff70fe1f48ded5361583` |
| `UAT-01/B-Visit.docx` | `98155b452a0f53a964d369f117238289eb0c936caaf010856ea45480e4196ee5` |

对应真实界面实测步骤见 `../state/STATE_TABLE.md`、截图见 `../screenshots/`、
运行日志见 `../logs/real-ui-run.log`，自动化测试见 `clinical-crf-to-cdisc/tests/test_room02_questions.py`。
