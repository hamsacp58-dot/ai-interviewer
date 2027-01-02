const loginForm = document.getElementById("loginForm");
const signupForm = document.getElementById("signupForm");
const formError = document.getElementById("formError");
const formMessage = document.getElementById("formMessage");

function getErrorMessage(data, fallback) {
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    const messages = data.detail
      .map((item) => item && typeof item.msg === "string" ? item.msg : "")
      .filter(Boolean);
    if (messages.length) return messages.join(" ");
  }
  return fallback;
}

document.querySelectorAll(".password-toggle").forEach((toggle) => {
  toggle.addEventListener("click", () => {
    const input = document.getElementById(toggle.dataset.target);
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    toggle.textContent = show ? "Hide" : "Show";
    toggle.setAttribute("aria-label", show ? "Hide password" : "Show password");
  });
});

async function submitAccount(form, endpoint, button) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    formError.textContent = "";

    const fields = Object.fromEntries(new FormData(form).entries());
    const email = String(fields.email || "").trim();
    const password = String(fields.password || "");

    if (!email || !password) {
      formError.textContent = "Enter your email address and password.";
      return;
    }
    if (signupForm && !String(fields.name || "").trim()) {
      formError.textContent = "Enter your full name.";
      return;
    }
    if (signupForm && password.length < 8) {
      formError.textContent = "Password must be at least 8 characters.";
      return;
    }
    if (
      signupForm
      && (!/[a-z]/.test(password) || !/[A-Z]/.test(password) || !/[0-9]/.test(password))
    ) {
      formError.textContent =
        "Password must include uppercase and lowercase letters and at least one number.";
      return;
    }

    button.disabled = true;
    const originalText = button.textContent;
    button.textContent = endpoint === "/api/auth/signup" ? "Creating account..." : "Logging in...";

    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(fields),
      });
      let data = {};
      try {
        data = await response.json();
      } catch (_) {
        data = {};
      }
      if (!response.ok) {
        throw new Error(getErrorMessage(data, "Unable to complete your request."));
      }
      if (data.status === "verification_required") {
        formMessage.textContent = `We sent a verification link to ${data.email}. Verify your email before logging in.`;
        formMessage.classList.remove("hidden");
        const resendForm = document.getElementById("resendVerificationForm");
        if (resendForm) {
          resendForm.classList.remove("hidden");
          document.getElementById("resendEmail").value = data.email;
        }
        button.disabled = true;
        return;
      }
      window.location.assign("/dashboard");
    } catch (error) {
      formError.textContent = error.message || "Unable to complete your request.";
      button.disabled = false;
      button.textContent = originalText;
    }
  });
}

if (loginForm) {
  submitAccount(loginForm, "/api/auth/login", document.getElementById("loginButton"));
}
if (signupForm) {
  submitAccount(signupForm, "/api/auth/signup", document.getElementById("signupButton"));
}

async function submitEmailRequest(form, endpoint, successMessage) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    formError.textContent = "";
    formMessage.textContent = "";
    const button = form.querySelector("button[type='submit']");
    button.disabled = true;
    try {
      const email = String(new FormData(form).get("email") || "").trim();
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(getErrorMessage(data, "Unable to send the request."));
      formMessage.textContent = successMessage;
      formMessage.classList.remove("hidden");
    } catch (error) {
      formError.textContent = error.message || "Unable to send the request.";
    } finally {
      button.disabled = false;
    }
  });
}

const resendVerificationForm = document.getElementById("resendVerificationForm");
if (resendVerificationForm) {
  submitEmailRequest(
    resendVerificationForm,
    "/api/auth/verification/resend",
    "If the account exists and is unverified, a new link has been sent."
  );
}

const resetRequestForm = document.getElementById("resetRequestForm");
if (resetRequestForm) {
  submitEmailRequest(
    resetRequestForm,
    "/api/auth/password-reset",
    "If a verified account exists for that email, a reset link has been sent."
  );
}

const verifyStatus = document.getElementById("verifyStatus");
if (verifyStatus) {
  const token = new URLSearchParams(window.location.hash.slice(1)).get("token");
  window.history.replaceState(null, "", "/verify-email");
  if (!token) {
    verifyStatus.textContent = "This verification link is missing or invalid.";
  } else {
    fetch("/api/auth/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    }).then(async (response) => {
      const data = await response.json();
      if (!response.ok) throw new Error(getErrorMessage(data, "Email verification failed."));
      verifyStatus.textContent = "Your email is verified. You can now log in.";
      document.getElementById("verifyLoginLink").classList.remove("hidden");
    }).catch((error) => {
      verifyStatus.textContent = error.message || "Email verification failed.";
    });
  }
}

const resetConfirmForm = document.getElementById("resetConfirmForm");
if (resetConfirmForm) {
  const token = new URLSearchParams(window.location.hash.slice(1)).get("token");
  window.history.replaceState(null, "", "/reset-password");
  resetConfirmForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    formError.textContent = "";
    formMessage.textContent = "";
    if (!token) {
      formError.textContent = "This password reset link is missing or invalid.";
      return;
    }
    const password = document.getElementById("newPassword").value;
    if (password.length < 8) {
      formError.textContent = "Password must be at least 8 characters.";
      return;
    }
    if (!/[a-z]/.test(password) || !/[A-Z]/.test(password) || !/[0-9]/.test(password)) {
      formError.textContent =
        "Password must include uppercase and lowercase letters and at least one number.";
      return;
    }
    const button = document.getElementById("resetButton");
    button.disabled = true;
    try {
      const response = await fetch("/api/auth/password-reset/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, password }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(getErrorMessage(data, "Password reset failed."));
      formMessage.textContent = "Password updated. Log in with your new password.";
      formMessage.classList.remove("hidden");
      resetConfirmForm.reset();
    } catch (error) {
      formError.textContent = error.message || "Password reset failed.";
    } finally {
      button.disabled = false;
    }
  });
}
