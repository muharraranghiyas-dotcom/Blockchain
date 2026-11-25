# Midnight Studio
## Blockchain Hak Cipta & Royalti Musik

### 1. Deskripsi Proyek
Midnight Studio merupakan aplikasi berbasis blockchain untuk mencatat kepemilikan karya musik, melakukan verifikasi data karya, serta mengelola informasi royalti secara transparan.

### 2. Teknologi
- Python
- Streamlit
- Web3.py
- Solidity
- Hardhat
- MetaMask

### 3. Fitur Aplikasi
- Dashboard
- Music Catalog
- Register Music
- Music Detail
- Royalty Distribution
- Royalty History
- Wallet & Transaction
- Voting Validator

### 4. Persiapan
Pastikan sudah menginstal:
- Node.js dan npm
- Python
- MetaMask
- Visual Studio Code

### 5. Instalasi
```bash
npm install
pip install -r requirements.txt
```

### 6. Kompilasi Smart Contract
```bash
npx hardhat clean
npx hardhat compile
```

### 7. Menjalankan Blockchain Lokal
```bash
npx hardhat node
```

### 8. Deployment Smart Contract
```bash
npx hardhat run scripts/deploy.js --network localhost
```

### 9. Menjalankan Aplikasi
```bash
streamlit run app.py
```

### 10. Koneksi Wallet
Hubungkan MetaMask ke jaringan Hardhat Local dengan RPC localhost dan Chain ID 31337.

### 11. Struktur Integrasi
Aplikasi menggunakan Web3.py untuk berkomunikasi dengan smart contract melalui ABI dan alamat kontrak hasil deployment.

### 12. Pengujian
Pengujian mencakup registrasi musik, voting validator, pencatatan pemutaran, pembacaan data musik, dan transaksi royalti.