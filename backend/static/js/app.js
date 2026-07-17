let capturedRatios = null;

document.getElementById("captureBtn").addEventListener("click", async () => {

    const response = await fetch("/api/register/capture-face", {
        method:"POST"
    });

    const data = await response.json();

console.log(data);

if(!data.ok){
    alert("ERROR:\n" + data.message);
    return;
}

capturedRatios = data.ratios;

alert("Face captured successfully");

document.getElementById("registerBtn").addEventListener("click", async () => {

    if(!capturedRatios){
        alert("Capture face first");
        return;
    }

    const image =
        document.getElementById("registerImage").files[0];

    const formData = new FormData();

    formData.append("id_image", image);
    formData.append("ratios", JSON.stringify(capturedRatios));

    const response =
        await fetch("/api/register/complete",{
            method:"POST",
            body:formData
        });

    const result = await response.json();

    document.getElementById("registerResult")
        .textContent =
        JSON.stringify(result,null,4);
});
});

document.getElementById("verifyBtn").addEventListener("click", async () => {

    const image =
        document.getElementById("verifyImage").files[0];

    const formData = new FormData();

    formData.append("verify_image", image);

    const response =
        await fetch("/api/verify",{
            method:"POST",
            body:formData
        });

    const result = await response.json();

    document.getElementById("verifyResult")
        .textContent =
        JSON.stringify(result,null,4);
});
