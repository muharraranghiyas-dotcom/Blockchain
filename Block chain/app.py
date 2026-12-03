import streamlit as st
import streamlit.components.v2 as components
from web3 import Web3

# =========================================================
# KONFIGURASI HALAMAN
# =========================================================

RPC_URL = "http://127.0.0.1:8545"

st.set_page_config(
    page_title="Platform Hak Cipta & Royalti Digital",
    page_icon="🎵",
    layout="wide",
)

st.title("🎵 Platform Hak Cipta & Royalti Digital")
st.caption("Manajemen Hak Cipta Transparan dan Pembayaran Royalti Otomatis berbasis Blockchain")

# =========================================================
# KOMPONEN METAMASK (JAVASCRIPT INTEGRATION)
# =========================================================

WALLET_HTML = """
<div style="padding: 10px; border-radius: 8px; border: 1px solid #ddd; background-color: #f9f9f9;">
  <button id="connect-wallet" type="button">
    Hubungkan Wallet MetaMask
  </button>
  <p id="wallet-status" style="margin-top: 8px; font-weight: 500;">Status: Wallet belum terhubung.</p>
</div>
"""

WALLET_CSS = """
button {
    padding: 0.6rem 1.2rem;
    border: none;
    border-radius: 6px;
    background-color: #FF4B4B;
    color: white;
    font-weight: 600;
    cursor: pointer;
    transition: background 0.3s;
}
button:hover {
    background-color: #E03E3E;
}
p {
    margin: 0;
    font-size: 0.9rem;
    overflow-wrap: anywhere;
}
"""

WALLET_JS = """
export default function(component) {
    const { parentElement, setStateValue } = component;
    const button = parentElement.querySelector("#connect-wallet");
    const status = parentElement.querySelector("#wallet-status");
    let mounted = true;

    async function readWallet() {
        if (!window.ethereum) return;
        const accounts = await window.ethereum.request({ method: "eth_accounts" });
        const chainId = await window.ethereum.request({ method: "eth_chainId" });

        if (!mounted) return;

        if (accounts && accounts.length > 0) {
            setStateValue("wallet", {
                address: accounts[0],
                chainId: chainId,
                connected: true
            });
            status.textContent = "Terhubung: " + accounts[0];
            button.textContent = "Wallet Terhubung";
        } else {
            setStateValue("wallet", {
                address: "",
                chainId: chainId,
                connected: false
            });
            status.textContent = "Status: Wallet belum terhubung.";
            button.textContent = "Hubungkan Wallet MetaMask";
        }
    }

    async function connectWallet() {
        if (!window.ethereum) {
            status.textContent = "MetaMask tidak ditemukan. Silakan pasang ekstensi MetaMask.";
            return;
        }
        try {
            status.textContent = "Menunggu konfirmasi MetaMask...";
            await window.ethereum.request({ method: "eth_requestAccounts" });
            await readWallet();
        } catch (error) {
            status.textContent = "Koneksi gagal: " + (error.message || "Batal dihubungkan.");
        }
    }

    function onAccountsChanged(accounts) {
        if (!mounted) return;
        readWallet();
    }

    function onChainChanged() {
        if (!mounted) return;
        readWallet();
    }

    button.addEventListener("click", connectWallet);

    if (window.ethereum) {
        window.ethereum.on("accountsChanged", onAccountsChanged);
        window.ethereum.on("chainChanged", onChainChanged);
        readWallet().catch(() => {});
    }

    return () => {
        mounted = false;
        button.removeEventListener("click", connectWallet);
        if (window.ethereum && window.ethereum.removeListener) {
            window.ethereum.removeListener("accountsChanged", onAccountsChanged);
            window.ethereum.removeListener("chainChanged", onChainChanged);
        }
    };
}
"""

wallet_component = components.component(
    name="copyright_metamask_wallet",
    html=WALLET_HTML,
    css=WALLET_CSS,
    js=WALLET_JS,
)

# =========================================================
# KONEKSI BLOCKCHAIN & WALLET
# =========================================================

w3 = Web3(Web3.HTTPProvider(RPC_URL, request_kwargs={"timeout": 5}))
rpc_connected = w3.is_connected()

# Sidebar: Status Jaringan & Wallet
with st.sidebar:
    st.header("⚙️ Status Jaringan")
    if rpc_connected:
        st.success("Hardhat Node: Terhubung")
        st.caption(f"Chain ID: `{w3.eth.chain_id}` | Block: `{w3.eth.block_number}`")
    else:
        st.error("Hardhat Node: Terputus")
        st.caption("Jalankan `npx hardhat node` di terminal.")
        
    st.divider()
    st.header("🔑 Autentikasi Wallet")
    wallet_result = wallet_component(
        key="copyright_metamask",
        default={"wallet": {"address": "", "chainId": "", "connected": False}},
        on_wallet_change=lambda: None,
    )
    
    wallet = wallet_result.wallet
    user_address = ""
    
    if wallet and wallet.get("connected") and wallet.get("address"):
        user_address = Web3.to_checksum_address(wallet["address"])
        st.write("**Alamat Anda:**")
        st.code(user_address, language="text")
        
        if rpc_connected:
            try:
                balance_wei = w3.eth.get_balance(user_address)
                balance_eth = w3.from_wei(balance_wei, "ether")
                st.metric("Saldo Wallet", f"{float(balance_eth):.4f} ETH")
            except Exception:
                st.warning("Gagal mengambil saldo.")

# =========================================================
# UTAMA: TAB NAVIGASI HAK CIPTA & ROYALTI
# =========================================================

tab1, tab2, tab3 = st.tabs([
    "📋 Pendaftaran Hak Cipta", 
    "💸 Pembayaran Royalti", 
    "🔍 Katalog Karya & Riwayat"
])

# ---------------------------------------------------------
# TAB 1: PENDAFTARAN HAK CIPTA KARYA
# ---------------------------------------------------------
with tab1:
    st.subheader("Registrasi Hak Cipta Karya Digital Baru")
    st.write("Daftarkan kepemilikan karya seni, musik, atau dokumen Anda ke Smart Contract.")

    with st.form("form_registrasi"):
        judul = st.text_input("Judul Karya / Musik", placeholder="Contoh: Lagu Kenangan Indah")
        pencipta = st.text_input("Nama Pencipta / Pemegang Hak", placeholder="Contoh: Mozarta Studio")
        tipe_karya = st.selectbox("Jenis Karya Digital", ["Musik / Audio", "Seni Visual / Gambar", "Naskah / Buku Digital", "Kode Sumber / Software"])
        hash_ipfs = st.text_input("IPFS Hash / Fingerprint File (Metadata)", placeholder="QmXoypizjW3WknFiJnKLwHCnL72vedxjQkDDP1mXWo6uco")
        tarif_royalti = st.number_input("Tarif Lisensi Royalti (ETH)", min_value=0.0001, value=0.01, step=0.001, format="%.4f")
        
        submit_reg = st.form_submit_button("Daftarkan Hak Cipta", type="primary")

    if submit_reg:
        if not user_address:
            st.warning("Silakan hubungkan wallet MetaMask Anda terlebih dahulu di sidebar.")
        elif not judul or not hash_ipfs:
            st.error("Judul Karya dan IPFS Hash wajib diisi!")
        else:
            st.success(f"Karya '{judul}' siap didaftarkan atas nama `{user_address}`!")
            st.info("Panggilan Smart Contract (Fungsi `registerWork`) akan dieksekusi melalui transaksi MetaMask.")

# ---------------------------------------------------------
# TAB 2: PEMBAYARAN ROYALTI
# ---------------------------------------------------------
with tab2:
    st.subheader("Pembayaran Lisensi / Royalti Penggunaan")
    st.write("Kirim pembayaran royalti secara transparan langsung ke dompet pencipta karya.")

    col_a, col_b = st.columns(2)
    with col_a:
        karya_id = st.text_input("ID Karya / Token ID", placeholder="Contoh: 101")
        penerima_royalti = st.text_input("Alamat Pemilik Karya (Address)", placeholder="0x...")
    
    with col_b:
        jumlah_royalti = st.number_input("Jumlah Bayar Royalti (ETH)", min_value=0.001, value=0.05, step=0.005, format="%.4f")
        catatan_lisensi = st.selectbox("Tipe Penggunaan", ["Penggunaan Komersial", "Lisensi Putar / Streaming", "Adaptasi Karya"])

    if st.button("Bayar Royalti Sekarang", type="primary"):
        if not user_address:
            st.error("Hubungkan wallet MetaMask Anda terlebih dahulu.")
        elif not penerima_royalti:
            st.error("Alamat penerima royalti tidak boleh kosong.")
        else:
            st.success(f"Menginisiasi transaksi pembayaran royalti sebesar {jumlah_royalti} ETH ke {penerima_royalti}...")
            st.info("Transaksi ini akan memicu panggilan fungsi `payRoyalty` di Smart Contract.")

# ---------------------------------------------------------
# TAB 3: KATALOG KARYA & RIWAYAT
# ---------------------------------------------------------
with tab3:
    st.subheader("Katalog Hak Cipta & Riwayat Pembayaran")
    
    # Contoh Tampilan Data Terdaftar
    st.markdown("##### 🎵 Daftar Karya Terdaftar pada Smart Contract")
    karya_dummy = [
        {"ID": "1", "Judul": "Simfoni Cirebon", "Pencipta": "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266", "Tarif (ETH)": "0.02", "Status": "Aktif"},
        {"ID": "2", "Judul": "Batik Digital Vol.1", "Pencipta": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8", "Tarif (ETH)": "0.05", "Status": "Aktif"}
    ]
    st.table(karya_dummy)

    st.markdown("##### 📜 Riwayat Distribusi Royalti")
    riwayat_dummy = [
        {"Tx Hash": "0xabc123...", "Dari": "0x7099...", "Penerima": "0xf39F...", "Jumlah": "0.02 ETH", "Waktu": "2026-11-06 14:20"},
    ]
    st.dataframe(riwayat_dummy, use_container_width=True)

# =========================================================
# FOOTER INFORMASI
# =========================================================
st.divider()
st.caption("Hak Cipta & Royalti DApps v1.0 | Menggunakan Streamlit + Web3.py + Hardhat Integration")