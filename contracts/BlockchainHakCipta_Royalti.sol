// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;
pragma experimental SMTChecker;

import "@openzeppelin/contracts/token/ERC721/ERC721.sol";

/// @title Blockchain Hak Cipta Lagu (UTS Blockchain)
/// @notice Data lagu diajukan -> divoting validator (PoA / PBFT) -> jika disepakati
///         dicatat sebagai blok berantai hash dan dicetak menjadi NFT (ERC721).
contract BlockchainHakCipta is ERC721 {

    // ===================== ENUM =====================
    enum JenisData { HakCipta, Spotify, YouTube, Pembayaran }
    enum Konsensus { PoA, PBFT }
    enum Role { LembagaHakCipta, LabelMusik, PlatformStreaming }
    enum StatusProposal { Menunggu, Disepakati, Ditolak }

    // ===================== STRUCT =====================
    struct DataLagu {
        JenisData jenis;
        uint256 idLagu;
        string judulLagu;
        string aktor;
        string pemegangHakCipta;
        uint16 tahun;
        uint256 jumlahRoyalti;
        address pengaju;
    }

    struct Block {
        uint256 index;
        uint256 timestamp;
        DataLagu data;
        bytes32 previousHash;
        bytes32 hash;
        address validator;
        Konsensus konsensus;
    }

    struct Proposal {
        DataLagu data;
        Konsensus konsensus;
        StatusProposal status;
        uint256 setuju;
        uint256 tolak;
    }

    // ===================== STATE =====================
    address public owner;
    Block[] public chain;
    Proposal[] private proposals;

    address[] public validators;
    mapping(address => bool) public isValidator;
    mapping(address => Role) public roleValidator;

    Konsensus public konsensusAktif = Konsensus.PoA;

    mapping(uint256 => bool) public idLaguDipakai;                 // cegah duplikasi ID lagu
    mapping(uint256 => mapping(address => bool)) public sudahVote; // cegah vote ganda

    uint256 private nextTokenId = 1;
    mapping(uint256 => uint256) public tokenToBlock;

    // ---- Perhitungan royalti ----
    mapping(JenisData => uint256) public tarifPerPemutaran; // tarif per 1x putar (Spotify / YouTube)
    uint256 public persenPencipta = 70;                     // bagian pemilik NFT (%), sisanya untuk label
    mapping(uint256 => uint256) public totalRoyalti;        // akumulasi royalti per idLagu
    mapping(uint256 => uint256) public idLaguToToken;
    address public penerimaLabel;

    mapping(uint256 => bool) public royaltiSudahDibayar;       // idLagu -> tokenId (0 = belum terdaftar)

    // ===================== EVENT =====================
    event ValidatorDitambah(address indexed validator, Role role);
    event KonsensusDiubah(Konsensus konsensus);
    event ProposalDiajukan(uint256 indexed idProposal, uint256 indexed idLagu, address indexed pengaju);
    event Voting(uint256 indexed idProposal, address indexed validator, bool setuju);
    event StatusBerubah(uint256 indexed idProposal, StatusProposal status);
    event BlokDitambah(uint256 indexed index, bytes32 hash, address validator);
    event NFTDicetak(uint256 indexed tokenId, address indexed pemilik, uint256 indexed idLagu);
    event TarifDiubah(JenisData indexed jenis, uint256 tarif);
    event PersenDiubah(uint256 persenPencipta);
    event PemutaranDicatat(uint256 indexed idLagu, JenisData indexed jenis, uint256 jumlahPemutaran, uint256 royalti, uint256 totalBaru);
    event DanaRoyaltiMasuk(address pengirim, uint256 jumlah);
    event RoyaltiDibayar(
        uint256 indexed idLagu,
        address pencipta,
        address label,
        uint256 bagianPencipta,
        uint256 bagianLabel
    );
    event PenerimaLabelDiubah(address label);

    // ===================== MODIFIER =====================
    modifier onlyOwner() {
        require(msg.sender == owner, "Hanya owner");
        _;
    }

    modifier onlyValidator() {
        require(isValidator[msg.sender], "Bukan validator");
        _;
    }

    // ===================== CONSTRUCTOR =====================
    constructor() ERC721("MusicCopyrightToken", "MCT") {
        owner = msg.sender;
        isValidator[msg.sender] = true;
        validators.push(msg.sender);
        roleValidator[msg.sender] = Role.LembagaHakCipta;

        DataLagu memory genesis = DataLagu({
            jenis: JenisData.HakCipta,
            idLagu: 0,
            judulLagu: "Genesis Block",
            aktor: "-",
            pemegangHakCipta: "-",
            tahun: 2026,
            jumlahRoyalti: 0,
            pengaju: msg.sender
        });

        _tambahBlock(genesis, Konsensus.PoA, msg.sender);
    }

    // ===================== ADMIN =====================
    function tambahValidator(address v, Role r) external onlyOwner {
        require(v != address(0), "Alamat tidak valid");
        require(!isValidator[v], "Sudah menjadi validator");
        isValidator[v] = true;
        validators.push(v);
        roleValidator[v] = r;
        emit ValidatorDitambah(v, r);
    }

    function setKonsensus(Konsensus k) external onlyOwner {
        konsensusAktif = k;
        emit KonsensusDiubah(k);
    }

    // ===================== 1) TAMBAH DATA (SKENARIO BERHASIL / GAGAL) =====================
    function tambahData(
        JenisData jenis,
        uint256 idLagu,
        string memory judulLagu,
        string memory aktor,
        string memory pemegangHakCipta,
        uint16 tahun,
        uint256 jumlahRoyalti
    ) external returns (uint256 idProposal) {
        DataLagu memory d = DataLagu({
            jenis: jenis,
            idLagu: idLagu,
            judulLagu: judulLagu,
            aktor: aktor,
            pemegangHakCipta: pemegangHakCipta,
            tahun: tahun,
            jumlahRoyalti: jumlahRoyalti,
            pengaju: msg.sender
        });

        _validasi(d);

        idLaguDipakai[idLagu] = true;
        idProposal = proposals.length;
        proposals.push(Proposal({
            data: d,
            konsensus: konsensusAktif,
            status: StatusProposal.Menunggu,
            setuju: 0,
            tolak: 0
        }));

        // Invariansi SMTChecker: Jumlah proposal selalu bertambah 1 & ID lagu terkunci
        assert(proposals.length == idProposal + 1);
        assert(idLaguDipakai[idLagu]);

        emit ProposalDiajukan(idProposal, idLagu, msg.sender);
    }

    function _validasi(DataLagu memory d) internal view {
        require(d.idLagu > 0, "ID lagu harus > 0");
        require(!idLaguDipakai[d.idLagu], "ID lagu sudah terdaftar");
        require(bytes(d.judulLagu).length > 0, "Judul kosong");
        require(bytes(d.aktor).length > 0, "Aktor kosong");
        require(bytes(d.pemegangHakCipta).length > 0, "Pemegang hak cipta kosong");
        require(d.tahun >= 1900 && d.tahun <= 2100, "Tahun tidak valid");
        if (d.jenis == JenisData.Pembayaran) {
            require(d.jumlahRoyalti > 0, "Royalti pembayaran harus > 0");
        }
    }

    // ===================== 2) VOTING / PERUBAHAN STATUS =====================
    /// @notice Validator memberi suara. Status proposal: Menunggu -> Disepakati / Ditolak.
    function vote(uint256 idProposal, bool setuju) external onlyValidator {
        require(idProposal < proposals.length, "Proposal tidak ditemukan");
        Proposal storage p = proposals[idProposal];
        require(p.status == StatusProposal.Menunggu, "Proposal sudah final");
        require(!sudahVote[idProposal][msg.sender], "Validator sudah voting");

        sudahVote[idProposal][msg.sender] = true;
        if (setuju) { p.setuju++; } else { p.tolak++; }
        emit Voting(idProposal, msg.sender, setuju);

        _evaluasi(idProposal);
    }

    function _evaluasi(uint256 idProposal) internal {
        Proposal storage p = proposals[idProposal];
        uint256 n = validators.length;
        bool disepakati;
        bool ditolak;

        if (p.konsensus == Konsensus.PoA) {
            // PoA: satu validator berwenang sudah cukup
            disepakati = p.setuju >= 1;
            ditolak = !disepakati && p.tolak >= 1;
        } else {
            // PBFT: butuh lebih dari 2/3 validator setuju
            disepakati = p.setuju * 3 > n * 2;
            // jika yang menolak >= 1/3, suara 2/3 mustahil tercapai
            ditolak = !disepakati && p.tolak * 3 >= n;
        }

        if (disepakati) {
            p.status = StatusProposal.Disepakati;
            emit StatusBerubah(idProposal, StatusProposal.Disepakati);
            _tambahBlock(p.data, p.konsensus, msg.sender);
        } else if (ditolak) {
            p.status = StatusProposal.Ditolak;
            idLaguDipakai[p.data.idLagu] = false; // ID boleh diajukan ulang
            emit StatusBerubah(idProposal, StatusProposal.Ditolak);
        }
    }

    // ===================== INTERNAL: BLOK + NFT =====================
    function _tambahBlock(DataLagu memory d, Konsensus k, address validator) internal {
        uint256 idx = chain.length;
        bytes32 prev = idx == 0 ? bytes32(0) : chain[idx - 1].hash;
        bytes32 h = keccak256(abi.encode(idx, block.timestamp, d, prev));

        chain.push(Block({
            index: idx,
            timestamp: block.timestamp,
            data: d,
            previousHash: prev,
            hash: h,
            validator: validator,
            konsensus: k
        }));

        // Invariansi SMTChecker: Panjang chain selalu bertambah 1 (append-only)
        assert(chain.length == idx + 1);

        emit BlokDitambah(idx, h, validator);

        if (d.idLagu != 0) {
            uint256 tokenId = nextTokenId;
            nextTokenId++;
            _mint(d.pengaju, tokenId); // _mint (bukan _safeMint) agar voting tidak macet
            tokenToBlock[tokenId] = idx;
            idLaguToToken[d.idLagu] = tokenId;
            emit NFTDicetak(tokenId, d.pengaju, d.idLagu);
        }
    }

    // ===================== PERHITUNGAN ROYALTI =====================
    /// @notice Owner mengatur tarif royalti per 1x pemutaran untuk Spotify / YouTube.
    function setTarif(JenisData jenis, uint256 tarif) external onlyOwner {
        require(jenis == JenisData.Spotify || jenis == JenisData.YouTube, "Tarif hanya untuk Spotify/YouTube");
        require(tarif > 0, "Tarif harus > 0");
        tarifPerPemutaran[jenis] = tarif;
        emit TarifDiubah(jenis, tarif);
    }

    /// @notice Owner mengatur persentase bagian pemilik NFT (0-100). Sisanya untuk label.
    function setPersenPencipta(uint256 persen) external onlyOwner {
        require(persen <= 100, "Persen maksimal 100");
        persenPencipta = persen;
        emit PersenDiubah(persen);
    }

    /// @notice Validator mencatat jumlah pemutaran; royalti = jumlahPemutaran x tarif.
    function catatPemutaran(uint256 idLagu, JenisData jenis, uint256 jumlahPemutaran)
        external onlyValidator returns (uint256 royalti)
    {
        require(idLaguToToken[idLagu] != 0, "Lagu belum terdaftar");
        require(jenis == JenisData.Spotify || jenis == JenisData.YouTube, "Jenis harus Spotify/YouTube");
        require(jumlahPemutaran > 0, "Jumlah pemutaran harus > 0");

        uint256 tarif = tarifPerPemutaran[jenis];
        require(tarif > 0, "Tarif belum diatur");

        uint256 royaltiSebelum = totalRoyalti[idLagu];
        royalti = jumlahPemutaran * tarif;
        totalRoyalti[idLagu] += royalti;

        // Invariansi SMTChecker: Akumulasi totalRoyalti tidak pernah berkurang
        assert(totalRoyalti[idLagu] == royaltiSebelum + royalti);
        assert(totalRoyalti[idLagu] > royaltiSebelum);

        emit PemutaranDicatat(idLagu, jenis, jumlahPemutaran, royalti, totalRoyalti[idLagu]);
    }

    /// @notice Pembagian royalti: bagian pencipta = total x persen / 100, sisanya label.
    function hitungBagiHasil(uint256 idLagu) public view returns (uint256 bagianPencipta, uint256 bagianLabel) {
        require(idLaguToToken[idLagu] != 0, "Lagu belum terdaftar");
        uint256 total = totalRoyalti[idLagu];
        bagianPencipta = (total * persenPencipta) / 100;
        bagianLabel = total - bagianPencipta; // sisa dibulatkan ke label agar tidak ada yang hilang
    }

    function ringkasanRoyalti(uint256 idLagu) external view returns (
        uint256 total, uint256 bagianPencipta, uint256 bagianLabel, address penerimaPencipta
    ) {
        (bagianPencipta, bagianLabel) = hitungBagiHasil(idLagu);
        total = totalRoyalti[idLagu];
        penerimaPencipta = ownerOf(idLaguToToken[idLagu]);
    }

    // ===================== PEMBAYARAN ROYALTI =====================
    function setPenerimaLabel(address alamatLabel) external onlyOwner {
        require(alamatLabel != address(0), "Alamat label kosong");
        penerimaLabel = alamatLabel;
        emit PenerimaLabelDiubah(alamatLabel);
    }

    function depositRoyalti() external payable onlyOwner {
        require(msg.value > 0, "Dana harus > 0");
        emit DanaRoyaltiMasuk(msg.sender, msg.value);
    }

    function bayarRoyalti(uint256 idLagu) external onlyOwner {
        require(idLaguToToken[idLagu] != 0, "Lagu belum terdaftar");
        require(!royaltiSudahDibayar[idLagu], "Sudah dibayar");
        require(penerimaLabel != address(0), "Alamat label belum diatur");

        (uint256 bagianPencipta, uint256 bagianLabel) = hitungBagiHasil(idLagu);

        address pencipta = ownerOf(idLaguToToken[idLagu]);
        uint256 totalBayar = bagianPencipta + bagianLabel;

        require(totalBayar > 0, "Royalti kosong");
        require(address(this).balance >= totalBayar, "Saldo kontrak kurang");

        royaltiSudahDibayar[idLagu] = true;

        (bool suksesPencipta, ) = payable(pencipta).call{
            value: bagianPencipta
        }("");
        require(suksesPencipta, "Pembayaran pencipta gagal");

        (bool suksesLabel, ) = payable(penerimaLabel).call{
            value: bagianLabel
        }("");
        require(suksesLabel, "Pembayaran label gagal");

        emit RoyaltiDibayar(
            idLagu,
            pencipta,
            penerimaLabel,
            bagianPencipta,
            bagianLabel
        );
    }

    // ===================== BACA DATA =====================
    function jumlahBlok() external view returns (uint256) {
        return chain.length;
    }

    function jumlahProposal() external view returns (uint256) {
        return proposals.length;
    }

    function jumlahValidator() external view returns (uint256) {
        return validators.length;
    }

    function getBlock(uint256 index) external view returns (Block memory) {
        require(index < chain.length, "Blok tidak ada");
        return chain[index];
    }

    function getProposal(uint256 idProposal) external view returns (Proposal memory) {
        require(idProposal < proposals.length, "Proposal tidak ditemukan");
        return proposals[idProposal];
    }

    function getDataByToken(uint256 tokenId) external view returns (DataLagu memory) {
        return chain[tokenToBlock[ownerOfCheck(tokenId)]].data;
    }

    function ownerOfCheck(uint256 tokenId) internal view returns (uint256) {
        ownerOf(tokenId); // revert jika token tidak ada
        return tokenId;
    }

    function getOwner(uint256 tokenId) external view returns (address) {
        return ownerOf(tokenId);
    }

    /// @notice Verifikasi integritas hash chain (menjelaskan konsep hashing & block).
    function verifikasiChain() external view returns (bool) {
        for (uint256 i = 0; i < chain.length; i++) {
            Block memory b = chain[i];
            bytes32 prev = i == 0 ? bytes32(0) : chain[i - 1].hash;
            if (b.previousHash != prev) return false;
            if (b.hash != keccak256(abi.encode(b.index, b.timestamp, b.data, b.previousHash))) return false;
        }
        return true;
    }
}