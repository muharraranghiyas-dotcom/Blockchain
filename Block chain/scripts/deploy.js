const hre = require("hardhat");

async function main() {
  // Sesuaikan "BlockchainHakCipta_Royalti" dengan nama contract utama pada file .sol Anda
  const ContractFactory = await hre.ethers.getContractFactory("BlockchainHakCipta");
  
  const contract = await ContractFactory.deploy();
  await contract.waitForDeployment();

  console.log("Deployment berhasil!");
  console.log("Alamat Kontrak (Contract Address):", await contract.getAddress());
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});