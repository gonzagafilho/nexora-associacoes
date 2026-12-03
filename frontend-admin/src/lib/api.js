export async function apiRequest(path, options = {}) {
  const token = options.token ?? localStorage.getItem("nexora_token");
  const isFormData = typeof FormData !== "undefined" && options.body instanceof FormData;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);
  const abort = () => controller.abort();
  if (options.signal?.aborted) controller.abort();
  else options.signal?.addEventListener("abort", abort, { once: true });
  let response;
  let body;
  try {
    response = await fetch(path, {
      ...options,
      signal: controller.signal,
      headers: {
        ...(isFormData ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options.headers || {})
      }
    });
    try { body = await response.json(); } catch (error) {
      if (controller.signal.aborted) throw error;
      body = {};
    }
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new Error("Serviço indisponível no momento. Tente novamente mais tarde.");
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener("abort", abort);
  }
  if (!response.ok) {
    const error = new Error([502, 503, 504].includes(response.status) ? "Serviço indisponível no momento. Tente novamente mais tarde." : (body.message || `Erro HTTP ${response.status}`));
    error.status = response.status;
    error.body = body;
    throw error;
  }
  return body;
}
