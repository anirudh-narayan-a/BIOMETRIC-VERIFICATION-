const loginForm = document.getElementById('loginForm');
const loginError = document.getElementById('loginError');

loginForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  loginError.hidden = true;

  const submitButton = event.submitter;
  submitButton.disabled = true;
  submitButton.dataset.originalText = submitButton.textContent;
  submitButton.textContent = 'Logging in...';

  try {
    const response = await fetch('/api/auth/login', {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username: document.getElementById('loginUsername').value.trim(),
        password: document.getElementById('loginPassword').value
      })
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.ok === false) {
      throw new Error(data.message || 'Invalid username or password');
    }
    window.location.href = '/dashboard';
  } catch (error) {
    loginError.textContent = error.message || 'Invalid username or password';
    loginError.hidden = false;
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = submitButton.dataset.originalText || 'Login';
  }
});
