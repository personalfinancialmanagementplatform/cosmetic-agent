# 獨立 Python 3.11 訓練設定

狀態：**設定與獨立入口已準備，尚未安裝或驗收；本設定不授權安裝。**

這份 profile 是原 Python 3.10 訓練環境的獨立候選，只將 Pillow12.3.0 改為13.0.0、filelock4.1.0 改為4.3.3，保留原有其餘43項清單內版本及3項原生套件。舊環境、啟動指向、checkpoint、資料切分與原始實驗紀錄不變。

| 項目 | 固定版本／條件 |
|---|---|
| Python | CPython3.11；微版本與interpreter路徑待現場確認後固定 |
| 平台 | Linux x86_64；所選wheel要求glibc>=2.28 |
| Torch | 2.8.0+rocm6.4 |
| torchvision | 0.23.0+rocm6.4 |
| pytorch-triton-rocm | 3.4.0 |
| ROCm／HIP | 保留6.4系列，沒有驅動或系統ROCm升級步驟 |
| pyarrow／NumPy | 25.0.1／2.2.6 |
| Pillow／filelock | 13.0.0／4.3.3 |

## 檔案用途

- `requirements.lock`：48項精確版本與SHA256，供未來**本機wheelhouse離線安裝**。檔內禁用索引與源碼封裝；安裝命令另外要求`--no-deps`，所有相依已明列。
- `sources.lock`：相同48項套件的官方精確wheel URL及SHA256，僅供取得安裝檔與核對來源。**不可直接交給pip install**；`--no-index`不會阻止pip下載直接URL。
- `profile.json`：兩份lock的SHA256、保留版本、全新目錄規則、離線安裝參數與必要前置條件。`null`欄位表示尚未確認，不可自行猜測或沿用舊環境。由新的`../../install_training_py311_rocm64.py`讀取，兩支舊安裝器保持原樣。

所有wheel雜湊來自2026-12-06取得的官方資料。三份原生wheel的METADATA已獨立核對metadata雜湊；wheel本體仍須取得後驗證，不能將公布的雜湊說成已完成安裝檔驗證。`sources.lock`保留精確檔名，避免拿cp310/macOS/CUDA安裝檔替代；cp310-abi3等穩定ABI wheel經相容標籤確認可支援cp311，不等於搬舊cp310-cp310套件。

## 安裝前必須完成的條件

1. 取得另一次安裝授權，核對實際學校環境及Python3.11微版本、來源、Linux/glibc/C++/ROCm函式庫。現場和設定不同就停止，不自動升級系統或忽略Requires-Python。
2. 核對指定NFS掛載，挑選**完全不存在**的新venv目錄，以及獨立wheelhouse和scratch。禁止借用或複製舊site-packages、共用可寫模型快取、修改現有launcher或使用`--system-site-packages`。
3. 根據sources逐檔取得48份wheel，核對檔名、SHA256、頂層METADATA的套件名稱／版本／Requires-Python、wheel標籤與完整相依。wheelhouse須完整、無額外封裝，置於已確認的私人目錄，防止核對後被其他程序替換。無自動重試、無缺檔時改用線上索引或源碼建置。
4. 確認主機專屬參數後使用新入口。**兩支舊安裝器都不能直接套這份profile**：`install_mi300x_training_env.py`綁定py310並複製舊原生套件；`install_training_from_cache.py`綁定Torch2.13/ROCm7.1並包含GPU計算。不得只替換lock檔名或略過原有digest檢查。這是腳本版本限制，不代表需要升級容器；新環境可在符合條件的同一容器內建立。

## 新入口：預設只檢查

從專案根目錄執行以下命令只讀取profile與locks，不查學校、不寫檔、不呼叫pip或任何子程序：

```sh
python3 -B experiments/skin-vlm/install_training_py311_rocm64.py
```

這個基本檢查可在Mac執行；顯示`configuration_valid=true`不表示目標主機或wheelhouse已準備好。

- 加`--wheelhouse /已存在的獨立wheelhouse`：讀取全部安裝檔，核對檔名、hash、頂層METADATA、Requires-Python及基本相依，不安裝。只需既有packaging或pip內附的metadata parser；缺少就停止，不自動補裝。
- 加`--check-host --python-version 3.11.18 --wheelhouse /已存在的獨立wheelhouse`：在目標Python下額外唯讀檢查Linux/x86_64、完整Python版本、glibc、持久儲存與NFS、私人wheelhouse、全新目標目錄、wheel實際host tag。只有`findmnt`這個唯讀子程序，逾時10秒，不查GPU。
- **真正安裝**還必須同時給`--install --confirm-profile training-py311-rocm64-pillow13-filelock433 --host-reviewed`，以及前項完整版本／wheelhouse。`--host-reviewed`是操作者確認已另行核對OS/C++/ROCm與原環境，不是程式已測GPU或可跳過人工核對的證據。`install_authorized=false`記錄目前只準備的授權；未來明確CLI安裝參數代表另一個操作，不是此文件自動授權。
- 預設新目標為`/mnt/goodagents/blink-runtime/envs/training-py311-rocm64-pillow13-filelock433`，可用`--venv`選同一父目錄下完全不存在的新目錄。空目錄、非空目錄、symlink均拒絕。scratch固定在新目標內，不接受共用舊服務的cache。
- 真正安裝前先檢查空間，再建立0700新目錄、複製wheel到其私人staging並重新核對hash。只使用staging安裝；不hardlink舊環境。venv/pip/check/metadata步驟各有120/1200/60/30秒上限，失敗留紀錄並停止，沒有自動重試或切換啟動指向。
- 入口只會寫`dependencies_installed_not_training_validated`，不會把安裝成功寫成GPU或訓練驗收通過。

### NFS 映射與安裝檔準備

當NFS將root建立的檔案映射到其他UID，不能只比較st_uid和程序UID，也不能一律允許65534。先在全新的0700準備目錄做一次限定的建立、寫入、讀回、改名、刪除探針，保留0600的`nfs-owner-evidence.json`。入口僅在明確提供`--nfs-owner-evidence`時接受映射；核對相同root caller、目錄路徑/device/inode/UID、實際探針結果、指定NFS掛載與24小時期限。收據、準備目錄及wheelhouse須維持私人權限，無chmod777或自動chown。這不提供對其他同樣被映射為該UID之NFS客戶端的額外隔離。

新`../../prepare_training_py311_wheels.py`只準備安裝檔，須明確傳入`--download --preparation-root`。要求空wheelhouse，從sources.lock逐項取得精確檔案；可讀既有有限範圍快取，但只有hash一致才複製，不hardlink、不修改舊快取。每份檔案最多一次循序下載，僅允許官方HTTPS來源與重新導向，20分鐘單檔上限，失敗立即停下、不重試。部分檔留在獨立download-staging，只有hash通過才移到wheelhouse。download-result.json記錄來源、大小與實際hash；不含pip安裝、模型載入或GPU指令。

使用者2026-12-06提供SSH盤點：系統3.10.12、Conda基底3.12.11、FastAPI/Router3.11.18、舊py_3.10為3.10.18、vLLM/TAIDE為3.10.20。本輪未重新連線確認。3.11.18只是候選；仍須核對其持久化base interpreter路徑，不共用正在運行的FastAPI或vLLM套件目錄。若候選不符合持久化條件就停止，不改系統Python、Conda或容器映像。

## 安裝入口應採用的順序（本次未執行）

1. 讀取並核對profile與lock digest，檢查所有前置條件、目錄及已驗證wheelhouse；失敗立即退出。不可先建立或覆寫目標才做驗證。
2. 使用指定Python3.11建立全新venv；不繼承環境的`PYTHONPATH`、`PYTHONHOME`、`LD_LIBRARY_PATH`、pip索引或機密。採最小環境白名單與profile指定的獨立快取目錄，不改全域環境變數。基礎Python與標準庫也必須留在持久儲存。
3. 新入口使用固定安全參數執行離線pip安裝：只用requirements.lock與私人staging wheelhouse，強制hash、`--no-index`、`--no-deps`、`--only-binary=:all:`及Python隔離模式。profile的`argv_template`用於說明，不當成任意shell或命令執行。此安裝分支本輪未實際執行。
4. 僅做`pip check`與dist-info精確版本核對；新環境套件應正好48項，包含鎖定的pip/setuptools。讀取metadata不等於import Torch；禁止安裝末尾自動探測GPU、載入模型、暖機、訓練或重啟服務。
5. 將Python完整版本、來源、lock/installer摘要、實際wheel雜湊、安裝報告與metadata核對結果寫到**新環境**，標示`dependencies_installed_not_training_validated`。安裝失敗時保留失敗紀錄，不切換launcher、不重試或自動刪除既有環境。

## 後續驗收與保留限制

後續只驗新增候選受影響的CPU圖片解碼/EXIF/resize/雜湊、Parquet schema與bytes、檔案鎖行為；固定小樣本、有逾時、不重跑無關已通過測試。圖片解碼雜湊會影響分組和crop種子，保留原始bytes、來源名稱、舊manifest/split/checkpoint，不能重建資料覆寫差異。NFS語意須在指定隔離位置驗證，Mac結果不能代替。

GPU／模型驗收另行定界。本profile沒有GPU執行步驟，也不代表GPU已隔離。保留Torch2.8亦保留其既有安全限制；準備新lock不代表舊環境已修補或GitHub Security警示已解除。

## 官方資料

- [PyTorch版本配對](https://pytorch.org/get-started/previous-versions/)
- [ROCm6.4 Torch](https://download.pytorch.org/whl/rocm6.4/torch/)、[torchvision](https://download.pytorch.org/whl/rocm6.4/torchvision/)、[Triton](https://download.pytorch.org/whl/rocm6.4/pytorch-triton-rocm/)
- [Pillow13](https://pypi.org/pypi/Pillow/13.0.0/json)、[filelock4.3.3](https://pypi.org/pypi/filelock/4.3.3/json)、[pyarrow25.0.1](https://pypi.org/pypi/pyarrow/25.0.1/json)

本次48項Python範圍與72條生效基本相依條件已於前輪metadata評估核對；不以重跑模型或已通過測試取代檔案核對。
