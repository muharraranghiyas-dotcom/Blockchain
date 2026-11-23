import html
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import streamlit as st
import streamlit.components.v2 as components
from web3 import Web3

# =========================================================
# KONFIGURASI (sesuaikan dengan project Hardhat-mu)
# =========================================================

RPC_URL = "http://127.0.0.1:8545"

PROJECT_DIR = Path(__file__).parent

# Alamat kontrak dibaca dari deployment.json (dibuat oleh scripts/deploy.js).
DEPLOYMENT_PATH = PROJECT_DIR / "deployment.json"

# ABI dibaca dari artifact hasil "npx hardhat compile".
ARTIFACT_PATH = (
    PROJECT_DIR
    / "artifacts"
    / "contracts"
    / "BlockchainHakCipta_Royalti.sol"
    / "BlockchainHakCipta.json"
)

# Urutan enum harus sama dengan yang ada di kontrak.
JENIS = ["Hak cipta", "Spotify", "YouTube"]
KONSENSUS = ["PoA", "PBFT"]
ROLE = ["Lembaga hak cipta", "Label musik", "Platform streaming"]
STATUS = ["Menunggu", "Disepakati", "Ditolak"]

st.set_page_config(
    page_title="Hak Cipta dan Royalti",
    page_icon="©",
    layout="wide",
)

# =========================================================
# TAMPILAN
# =========================================================

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,500;6..72,600&display=swap');

h1, h2, h3 {
    font-family: 'Newsreader', Georgia, serif !important;
    font-weight: 600 !important;
    letter-spacing: -0.01em;
}

.karya {
    background: #ffffff;
    border: 1px solid #D5DAE8;
    border-left: 5px solid #2F3E9E;
    border-radius: 4px;
    padding: 1.1rem 1.3rem 1rem;
    margin: 1rem 0 0.4rem;
}
.karya-kepala {
    display: flex;
    align-items: baseline;
    gap: 0.9rem;
    flex-wrap: wrap;
}
.karya-no {
    font-family: 'Newsreader', Georgia, serif;
    color: #2F3E9E;
    font-size: 1.05rem;
}
.karya-judul {
    font-family: 'Newsreader', Georgia, serif;
    font-size: 1.5rem;
    font-weight: 600;
    color: #1B2238;
}
.karya-data {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 0.7rem 1.5rem;
    margin-top: 0.9rem;
}
.karya-data .k {
    display: block;
    font-size: 0.8rem;
    color: #5B6480;
}
.karya-data .v {
    display: block;
    font-weight: 600;
    color: #1B2238;
    overflow-wrap: anywhere;
}
.lencana {
    font-size: 0.85rem;
    font-weight: 600;
    padding: 0.15rem 0.65rem;
    border-radius: 999px;
}
.lencana.menunggu { background: #FFF1CC; color: #7A5200; }
.lencana.disepakati { background: #DDF3EA; color: #0B6A52; }
.lencana.ditolak { background: #FBE3E3; color: #9B2226; }
</style>
""",
    unsafe_allow_html=True,
)

st.title("Hak Cipta dan Royalti")
st.caption(
    "Ajukan data lagu, biarkan validator memberi suara, lalu pantau NFT hak cipta dan royaltinya."
)

# =========================================================
# KOMPONEN JAVASCRIPT UNTUK METAMASK
# =========================================================

WALLET_HTML = """
<div>
  <button id="connect-wallet" type="button">
    Hubungkan dompet
  </button>
  <p id="wallet-status">Dompet belum terhubung.</p>
</div>
"""

WALLET_CSS = """
button {
    padding: 0.7rem 1rem;
    border: none;
    border-radius: 6px;
    background: var(--st-primary-color, #2F3E9E);
    color: white;
    font-weight: 600;
    cursor: pointer;
}

p {
    color: var(--st-text-color);
    overflow-wrap: anywhere;
}
"""

WALLET_JS = """
export default function(component) {
    const { parentElement, setStateValue } = component;

    const button = parentElement.querySelector("#connect-wallet");
    const status = parentElement.querySelector("#wallet-status");

    let mounted = true;

    function publish(accounts, chainId) {
        if (!mounted) return;

        const connected = Boolean(accounts && accounts.length > 0);

        setStateValue("wallet", {
            address: connected ? accounts[0] : "",
            chainId: chainId,
            connected: connected
        });

        status.textContent = connected
            ? "Terhubung: " + accounts[0].slice(0, 6) + "…" + accounts[0].slice(-4)
            : "Dompet belum terhubung.";
    }

    async function readWallet() {
        if (!window.ethereum) return;

        const accounts = await window.ethereum.request({
            method: "eth_accounts"
        });
        const chainId = await window.ethereum.request({
            method: "eth_chainId"
        });

        publish(accounts, chainId);
    }

    async function connectWallet() {
        if (!window.ethereum) {
            status.textContent =
                "MetaMask tidak ditemukan. Pasang ekstensi MetaMask.";
            return;
        }

        try {
            status.textContent = "Menunggu persetujuan di MetaMask…";

            await window.ethereum.request({
                method: "eth_requestAccounts"
            });

            await readWallet();
        } catch (error) {
            status.textContent =
                "Koneksi gagal: " +
                (error.message || "Kesalahan tidak diketahui");
        }
    }

    function onAccountsChanged(accounts) {
        window.ethereum.request({ method: "eth_chainId" })
            .then((chainId) => publish(accounts, chainId))
            .catch(() => {});
    }

    function onChainChanged(chainId) {
        window.ethereum.request({ method: "eth_accounts" })
            .then((accounts) => publish(accounts, chainId))
            .catch(() => {});
    }

    button.addEventListener("click", connectWallet);

    if (window.ethereum) {
        window.ethereum.on("accountsChanged", onAccountsChanged);
        window.ethereum.on("chainChanged", onChainChanged);

        // Baca koneksi yang sudah pernah diberi izin.
        readWallet().catch(() => {});
    }

    return () => {
        mounted = false;
        button.removeEventListener("click", connectWallet);

        if (window.ethereum && window.ethereum.removeListener) {
            window.ethereum.removeListener(
                "accountsChanged", onAccountsChanged
            );
            window.ethereum.removeListener(
                "chainChanged", onChainChanged
            );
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
# KONEKSI WEB3.PY
# =========================================================

w3 = Web3(
    Web3.HTTPProvider(
        RPC_URL,
        request_kwargs={"timeout": 5},
    )
)

# =========================================================
# CEK KONEKSI BLOCKCHAIN
# =========================================================

if not w3.is_connected():
    st.error(
        "Tidak dapat terhubung ke Hardhat Network. "
        "Pastikan Hardhat Node sedang berjalan."
    )
    st.stop()

# =========================================================
# LOAD CONTRACT ADDRESS
# =========================================================

if not DEPLOYMENT_PATH.exists():
    st.error(
        "File deployment.json tidak ditemukan. "
        "Silakan deploy smart contract terlebih dahulu."
    )
    st.stop()

with open(DEPLOYMENT_PATH, "r") as file:
    deployment_data = json.load(file)

CONTRACT_ADDRESS = Web3.to_checksum_address(
    deployment_data["address"]
)

# =========================================================
# LOAD CONTRACT ABI
# =========================================================

if not ARTIFACT_PATH.exists():
    st.error(
        "Artifact smart contract tidak ditemukan. "
        "Silakan compile smart contract terlebih dahulu."
    )
    st.stop()

with open(ARTIFACT_PATH, "r") as file:
    contract_artifact = json.load(file)

CONTRACT_ABI = contract_artifact["abi"]

# =========================================================
# INISIALISASI SMART CONTRACT
# =========================================================

contract = w3.eth.contract(
    address=CONTRACT_ADDRESS,
    abi=CONTRACT_ABI,
)

# Setelah node Hardhat dijalankan ulang, chain kosong kembali.
if not w3.eth.get_code(CONTRACT_ADDRESS):
    st.error(
        "Tidak ada kontrak di alamat pada deployment.json. "
        "Jalankan ulang deploy: npx hardhat run scripts/deploy.js --network localhost"
    )
    st.stop()

# =========================================================
# SIDEBAR: DOMPET, PERAN, DAN STATUS KONTRAK
# =========================================================

with st.sidebar:
    st.subheader("Dompet")

    wallet_result = wallet_component(
        key="royalti_metamask",
        default={
            "wallet": {
                "address": "",
                "chainId": "",
                "connected": False,
            }
        },
        on_wallet_change=lambda: None,
    )
    wallet = wallet_result.wallet

    address = None
    wallet_chain_id = None

    if wallet and wallet.get("connected") and wallet.get("address"):
        address = Web3.to_checksum_address(wallet["address"])
        try:
            wallet_chain_id = int(wallet["chainId"], 16)
        except (ValueError, TypeError):
            st.error("Chain ID dari MetaMask tidak valid.")

    network_ok = False

    st.caption(
        f"Hardhat, Chain ID {w3.eth.chain_id}, "
        f"blok node {w3.eth.block_number}"
    )

    if address:
        if wallet_chain_id != w3.eth.chain_id:
            st.warning(
                "Jaringan MetaMask berbeda dengan Hardhat. "
                "Pilih jaringan Hardhat Local di MetaMask."
            )
        else:
            network_ok = True
            saldo_eth = w3.from_wei(w3.eth.get_balance(address), "ether")
            st.metric("Saldo", f"{float(saldo_eth):.4f} ETH")

    can_act = bool(address and network_ok and contract)
    adalah_owner = False
    adalah_validator = False

    if can_act:
        adalah_owner = contract.functions.owner().call() == address
        adalah_validator = contract.functions.isValidator(address).call()

        peran = []
        if adalah_owner:
            peran.append("admin (pemilik kontrak)")
        if adalah_validator:
            nama_role = ROLE[contract.functions.roleValidator(address).call()]
            peran.append(f"validator ({nama_role.lower()})")
        st.caption("Peran: " + (" dan ".join(peran) or "pengguna biasa"))

    if contract:
        st.divider()
        st.subheader("Kontrak")
        st.caption(
            "Konsensus aktif: "
            + KONSENSUS[contract.functions.konsensusAktif().call()]
        )
        st.caption(
            f"{contract.functions.jumlahValidator().call()} validator, "
            f"{contract.functions.jumlahBlok().call()} blok"
        )
        if contract.functions.verifikasiChain().call():
            st.success("Rantai hash valid.")
        else:
            st.error("Rantai hash tidak valid.")
        st.code(CONTRACT_ADDRESS)

# =========================================================
# FUNGSI BANTU
# =========================================================


def short(text, head=6, tail=4):
    text = str(text)
    if len(text) <= head + tail + 1:
        return text
    return f"{text[:head]}…{text[-tail:]}"


def eth(wei):
    nilai = format(Web3.from_wei(wei, "ether"), "f")
    if "." in nilai:
        nilai = nilai.rstrip("0").rstrip(".")
    return f"{nilai} ETH"


def parse_data(d):
    jenis, id_lagu, judul, aktor, pemegang, tahun, pengaju = d
    return {
        "jenis": JENIS[jenis],
        "idLagu": id_lagu,
        "judul": judul,
        "aktor": aktor,
        "pemegang": pemegang,
        "tahun": tahun,
        "pengaju": pengaju,
    }


def baca_blok():
    hasil = []
    for i in range(contract.functions.jumlahBlok().call()):
        idx, waktu, d, prev, h, validator, kons = (
            contract.functions.getBlock(i).call()
        )
        hasil.append(
            {
                "index": idx,
                "waktu": waktu,
                "data": parse_data(d),
                "prev": Web3.to_hex(prev),
                "hash": Web3.to_hex(h),
                "validator": validator,
                "konsensus": kons,
            }
        )
    return hasil


def lencana(status):
    nama = STATUS[status]
    return f'<span class="lencana {nama.lower()}">{nama}</span>'


def kartu(no, d, fields, badge=""):
    esc = html.escape
    isi = "".join(
        f'<div><span class="k">{esc(k)}</span>'
        f'<span class="v">{esc(str(v))}</span></div>'
        for k, v in fields
    )
    st.markdown(
        '<div class="karya">'
        '<div class="karya-kepala">'
        f'<span class="karya-no">{esc(no)}</span>'
        f'<span class="karya-judul">{esc(d["judul"])}</span>{badge}'
        "</div>"
        f'<div class="karya-data">{isi}</div></div>',
        unsafe_allow_html=True,
    )


def kirim(fn, label, value=0):
    """Kirim transaksi dari dompet yang terhubung, lalu muat ulang halaman."""
    if address not in w3.eth.accounts:
        st.error(
            "Akun ini bukan akun bawaan Hardhat, sehingga node lokal "
            "tidak bisa menandatangani transaksinya."
        )
        return

    try:
        tx_hash = fn.transact({"from": address, "value": value})
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
    except Exception as error:
        st.error(f"{label} gagal.")
        st.caption(str(error))
        return

    if receipt.status != 1:
        st.error(f"{label} ditolak oleh kontrak.")
        return

    st.session_state["flash"] = (
        f"{label} berhasil. Hash transaksi: {Web3.to_hex(tx_hash)}"
    )
    st.rerun()


# =========================================================
# HALAMAN UTAMA
# =========================================================

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

try:
    blok = baca_blok()
except Exception as error:
    st.error(
        "Fungsi kontrak tidak cocok dengan yang dipakai aplikasi ini. "
        "Pastikan ARTIFACT_PATH menunjuk ke BlockchainHakCipta."
    )
    st.caption(str(error))
    st.stop()

lagu = [b for b in blok if b["data"]["idLagu"] != 0]
ZERO_ADDRESS = "0x" + "0" * 40


def nama_lagu(i):
    d = lagu[i]["data"]
    return f"{d['judul']} (ID {d['idLagu']})"


tab_katalog, tab_ajukan, tab_voting, tab_royalti, tab_bayar, tab_atur = st.tabs(
    ["Katalog lagu", "Ajukan data", "Voting", "Royalti", "Pembayaran", "Pengaturan"]
)

# ---------- Katalog lagu ----------
with tab_katalog:
    if not lagu:
        st.info(
            "Belum ada data yang disepakati. Ajukan data di tab Ajukan data, "
            "lalu minta validator memberi suara di tab Voting."
        )
    else:
        st.caption(f"{len(lagu)} data tercatat di rantai")

    for b in lagu:
        d = b["data"]
        total, bagian_pencipta, bagian_label, penerima = (
            contract.functions.ringkasanRoyalti(d["idLagu"]).call()
        )
        fields = [
            ("Jenis", d["jenis"]),
            ("Aktor", d["aktor"]),
            ("Pemegang hak cipta", d["pemegang"]),
            ("Tahun", d["tahun"]),
            ("Pemilik NFT", short(penerima)),
            ("Royalti tercatat", eth(total)),
            ("Sudah dibayar", eth(contract.functions.totalDibayar(d["idLagu"]).call())),
            ("Bagian pencipta", eth(bagian_pencipta)),
            ("Bagian label", eth(bagian_label)),
        ]

        kartu(f"ID {d['idLagu']}", d, fields)

        with st.expander(f"Detail blok {b['index']}"):
            waktu = datetime.fromtimestamp(b["waktu"]).strftime("%d/%m/%Y %H:%M")
            st.caption(
                f"Divalidasi oleh {short(b['validator'])} dengan "
                f"{KONSENSUS[b['konsensus']]} pada {waktu}"
            )
            st.caption("Hash blok sebelumnya")
            st.code(b["prev"])
            st.caption("Hash blok ini")
            st.code(b["hash"])

# ---------- Ajukan data ----------
with tab_ajukan:
    st.subheader("Ajukan data lagu")
    st.caption(
        "Data baru masuk sebagai proposal. Setelah validator menyepakati, "
        "data dicatat ke rantai dan NFT dicetak ke dompetmu."
    )

    jenis = st.selectbox("Jenis data", range(3), format_func=lambda i: JENIS[i])
    id_lagu = st.number_input("ID lagu", min_value=1, step=1, value=1)
    judul = st.text_input("Judul lagu")
    aktor = st.text_input("Aktor")
    pemegang = st.text_input("Pemegang hak cipta")
    tahun = st.number_input("Tahun", min_value=1900, max_value=2100, value=2026, step=1)
    id_dipakai = contract.functions.idLaguDipakai(int(id_lagu)).call()
    if id_dipakai:
        st.warning("ID lagu ini sudah dipakai. Pilih ID lain.")

    if not can_act:
        st.info("Hubungkan dompet di jaringan Hardhat untuk mengajukan data.")

    lengkap = all(x.strip() for x in (judul, aktor, pemegang))

    if st.button(
        "Ajukan data",
        type="primary",
        disabled=not (can_act and lengkap and not id_dipakai),
    ):
        kirim(
            contract.functions.tambahData(
                jenis,
                int(id_lagu),
                judul.strip(),
                aktor.strip(),
                pemegang.strip(),
                int(tahun),
            ),
            "Pengajuan data",
        )

# ---------- Voting ----------
with tab_voting:
    total_proposal = contract.functions.jumlahProposal().call()

    if total_proposal == 0:
        st.info("Belum ada proposal. Ajukan data lebih dulu di tab Ajukan data.")

    for pid in reversed(range(total_proposal)):
        data, kons, status, setuju, tolak = (
            contract.functions.getProposal(pid).call()
        )
        d = parse_data(data)

        kartu(
            f"Proposal {pid}",
            d,
            [
                ("Jenis", d["jenis"]),
                ("ID lagu", d["idLagu"]),
                ("Pengaju", short(d["pengaju"])),
                ("Konsensus", KONSENSUS[kons]),
                ("Suara setuju", setuju),
                ("Suara tolak", tolak),
            ],
            badge=lencana(status),
        )

        if status != 0:
            continue

        if not adalah_validator:
            st.caption("Hanya validator yang dapat memberi suara.")
        elif contract.functions.sudahVote(pid, address).call():
            st.caption("Kamu sudah memberi suara pada proposal ini.")
        else:
            col1, col2, _ = st.columns([1, 1, 4])
            if col1.button("Setuju", key=f"setuju_{pid}", type="primary"):
                kirim(contract.functions.vote(pid, True), "Suara setuju")
            if col2.button("Tolak", key=f"tolak_{pid}"):
                kirim(contract.functions.vote(pid, False), "Suara tolak")

# ---------- Royalti ----------
with tab_royalti:
    tarif_spotify = contract.functions.tarifPerPemutaran(1).call()
    tarif_youtube = contract.functions.tarifPerPemutaran(2).call()
    persen = contract.functions.persenPencipta().call()

    col1, col2, col3 = st.columns(3)
    col1.metric("Tarif Spotify per putar", eth(tarif_spotify))
    col2.metric("Tarif YouTube per putar", eth(tarif_youtube))
    col3.metric("Bagian pencipta", f"{persen}%")

    st.subheader("Catat pemutaran")

    if not adalah_validator:
        st.info("Hanya validator yang dapat mencatat pemutaran.")

    if not lagu:
        st.caption("Belum ada lagu terdaftar.")
    else:
        pilih = st.selectbox(
            "Lagu",
            range(len(lagu)),
            format_func=lambda i: (
                f"{lagu[i]['data']['judul']} (ID {lagu[i]['data']['idLagu']})"
            ),
        )
        platform = st.selectbox("Platform", [1, 2], format_func=lambda i: JENIS[i])
        jumlah = st.number_input("Jumlah pemutaran", min_value=1, value=1000, step=100)

        tarif = tarif_spotify if platform == 1 else tarif_youtube
        if tarif == 0:
            st.warning(
                "Tarif platform ini belum diatur. Pemilik kontrak "
                "mengaturnya di tab Pengaturan."
            )
        else:
            st.caption(f"Royalti yang akan dicatat: {eth(int(jumlah) * tarif)}")

        if st.button(
            "Catat pemutaran",
            type="primary",
            disabled=not (can_act and adalah_validator and tarif > 0),
        ):
            kirim(
                contract.functions.catatPemutaran(
                    lagu[pilih]["data"]["idLagu"], platform, int(jumlah)
                ),
                "Pencatatan pemutaran",
            )

# ---------- Pembayaran ----------
with tab_bayar:
    st.subheader("Bayar royalti")
    st.caption(
        "Hanya admin (pemilik kontrak) yang dapat membayar, dalam ETH. "
        "Dana langsung dibagi ke saldo pemilik NFT "
        "dan label sesuai persentase, lalu masing-masing menarik sendiri."
    )

    if not lagu:
        st.info("Belum ada lagu terdaftar.")
    else:
        pilih_bayar = st.selectbox(
            "Lagu yang dibayar", range(len(lagu)), format_func=nama_lagu
        )
        id_bayar = lagu[pilih_bayar]["data"]["idLagu"]
        tercatat = contract.functions.totalRoyalti(id_bayar).call()
        dibayar = contract.functions.totalDibayar(id_bayar).call()
        sisa = contract.functions.sisaRoyalti(id_bayar).call()
        penerima_label = contract.functions.penerimaLabel(id_bayar).call()

        col1, col2, col3 = st.columns(3)
        col1.metric("Royalti tercatat", eth(tercatat))
        col2.metric("Sudah dibayar", eth(dibayar))
        col3.metric("Belum dibayar", eth(sisa))

        label_ada = penerima_label != ZERO_ADDRESS
        if label_ada:
            st.caption(f"Penerima label: {penerima_label}")
        else:
            st.warning(
                "Penerima label lagu ini belum diatur. "
                "Pemilik kontrak mengaturnya di tab Pengaturan."
            )

        if sisa == 0:
            st.info(
                "Royalti lagu ini sudah lunas. Catat pemutaran baru di tab "
                "Royalti untuk menambah royalti."
            )

        if not adalah_owner:
            st.info(
                "Pembayaran royalti hanya dapat dilakukan oleh admin "
                "(pemilik kontrak)."
            )
        else:
            jumlah_bayar = st.number_input(
                "Jumlah dibayar (ETH)",
                min_value=0.0,
                value=float(Web3.from_wei(sisa, "ether")),
                step=0.001,
                format="%.6f",
            )
            bayar_wei = min(Web3.to_wei(Decimal(str(jumlah_bayar)), "ether"), sisa)

            if st.button(
                "Bayar royalti",
                type="primary",
                disabled=not (can_act and label_ada and bayar_wei > 0),
            ):
                kirim(
                    contract.functions.bayarRoyalti(id_bayar),
                    "Pembayaran royalti",
                    value=bayar_wei,
                )

    st.divider()
    st.subheader("Saldo royalti saya")
    if not address:
        st.info("Hubungkan dompet di sidebar untuk melihat saldo royaltimu.")
    else:
        saldo_royalti = contract.functions.saldoRoyalti(address).call()
        st.metric("Siap ditarik", eth(saldo_royalti))
        if st.button(
            "Tarik royalti",
            type="primary",
            disabled=not (can_act and saldo_royalti > 0),
        ):
            kirim(contract.functions.tarikRoyalti(), "Penarikan royalti")

# ---------- Pengaturan ----------
with tab_atur:
    if not adalah_owner:
        st.info("Pengaturan hanya bisa diubah oleh admin (pemilik kontrak).")

    st.subheader("Konsensus")
    aktif = contract.functions.konsensusAktif().call()
    konsensus_baru = st.radio(
        "Konsensus aktif",
        [0, 1],
        index=aktif,
        format_func=lambda i: KONSENSUS[i],
        horizontal=True,
        disabled=not adalah_owner,
    )
    if st.button("Ubah konsensus", disabled=not (adalah_owner and konsensus_baru != aktif)):
        kirim(contract.functions.setKonsensus(konsensus_baru), "Perubahan konsensus")

    st.divider()
    st.subheader("Tarif per pemutaran")
    jenis_tarif = st.selectbox(
        "Platform tarif", [1, 2], format_func=lambda i: JENIS[i],
        disabled=not adalah_owner,
    )
    tarif_baru = st.number_input(
        "Tarif per pemutaran (ETH)",
        min_value=0.0,
        value=0.000001,
        step=0.000001,
        format="%.9f",
        disabled=not adalah_owner,
    )
    tarif_wei = Web3.to_wei(Decimal(str(tarif_baru)), "ether")
    if st.button("Simpan tarif", disabled=not (adalah_owner and tarif_wei > 0)):
        kirim(contract.functions.setTarif(jenis_tarif, tarif_wei), "Penyimpanan tarif")

    st.divider()
    st.subheader("Bagian pencipta")
    persen_baru = st.slider(
        "Persentase untuk pemilik NFT", 0, 100, int(persen),
        disabled=not adalah_owner,
    )
    if st.button("Simpan persentase", disabled=not (adalah_owner and persen_baru != persen)):
        kirim(contract.functions.setPersenPencipta(persen_baru), "Perubahan persentase")

    st.divider()
    st.subheader("Penerima label")
    if not lagu:
        st.caption("Belum ada lagu terdaftar.")
    else:
        pilih_label = st.selectbox(
            "Lagu", range(len(lagu)), key="lagu_label",
            format_func=nama_lagu, disabled=not adalah_owner,
        )
        id_label = lagu[pilih_label]["data"]["idLagu"]
        saat_ini = contract.functions.penerimaLabel(id_label).call()
        st.caption(
            "Penerima saat ini: "
            + (saat_ini if saat_ini != ZERO_ADDRESS else "belum diatur")
        )
        alamat_label = st.text_input("Alamat dompet label", disabled=not adalah_owner)
        label_valid = (
            Web3.is_address(alamat_label.strip()) if alamat_label.strip() else False
        )
        if alamat_label.strip() and not label_valid:
            st.warning("Alamat tidak valid.")
        if st.button("Simpan penerima label", disabled=not (adalah_owner and label_valid)):
            kirim(
                contract.functions.setPenerimaLabel(
                    id_label, Web3.to_checksum_address(alamat_label.strip())
                ),
                "Penyimpanan penerima label",
            )

    st.divider()
    st.subheader("Validator")
    baris = []
    for i in range(contract.functions.jumlahValidator().call()):
        v = contract.functions.validators(i).call()
        baris.append(
            {
                "Alamat": v,
                "Peran": ROLE[contract.functions.roleValidator(v).call()],
            }
        )
    st.table(baris)

    alamat_baru = st.text_input("Alamat validator baru", disabled=not adalah_owner)
    role_baru = st.selectbox(
        "Peran", range(3), format_func=lambda i: ROLE[i], disabled=not adalah_owner
    )
    alamat_valid = Web3.is_address(alamat_baru.strip()) if alamat_baru.strip() else False
    if alamat_baru.strip() and not alamat_valid:
        st.warning("Alamat tidak valid.")

    if st.button("Tambah validator", disabled=not (adalah_owner and alamat_valid)):
        kirim(
            contract.functions.tambahValidator(
                Web3.to_checksum_address(alamat_baru.strip()), role_baru
            ),
            "Penambahan validator",
        )

# =========================================================
# CATATAN
# =========================================================

st.divider()
st.caption(
    "Transaksi dikirim ke jaringan Hardhat lokal. Jangan pakai akun uji coba "
    "ini di jaringan sungguhan."
)