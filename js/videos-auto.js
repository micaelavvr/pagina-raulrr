/* Mundo Católico: actualiza SOLO el src de los iframes existentes.
   No elimina tarjetas, botones, enlaces ni modifica el CSS. */
(() => {
  "use strict";

  // Orden, textos y destinos actuales de las tarjetas de canales.html.
  const channels = [
    { key: "ewtn", labels: ["Canal EWTN"] },
    { key: "pasolini", labels: ["Canal Padre Roberto Pasolini"] },
    { key: "rosell", labels: ["Canal Padre Carlos Rosell"] },
    { key: "munilla", labels: ["Canal Munilla"] },
    { key: "magnificat", labels: ["Canal Magnificat"] },
    { key: "vozcatolica", labels: ["Canal Voz Católica"] },
    { key: "ariel", labels: ["Canal Hno. Ariel Zuñiga", "Canal Hno Ariel Zuniga"] },
    { key: "percy", labels: ["Canal P. Percy Gutiérrez", "Canal Percy Gutiérrez"] },
    { key: "fraynelson", labels: ["Canal Fray Nelson Medina"] },
    { key: "hablarconjesus", labels: ["Canal Padre Juan Carlos Vásconez", "Canal Hablar con Jesús"] },
    { key: "barron", labels: ["Canal Robert Barron"] },
    { key: "romanelli", labels: ["Canal P. Gabriel Romanelli", "Canal Gabriel Romanelli"] }
  ];

  const normalize = (s) => (s || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();

  async function applyLatestVideos() {
    // La ruta absoluta funciona con /canales y con /canales.html en Netlify.
    let data;
    try {
      const response = await fetch("/data/videos.json", { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      data = await response.json();
    } catch (error) {
      console.warn("Mundo Católico: no se pudo consultar videos.json; se mantienen los videos actuales.", error);
      return;
    }

    const videos = data && data.channels;
    if (!videos || typeof videos !== "object") return;

    const cards = document.querySelectorAll(".channel-card");
    for (const card of cards) {
      const button = card.querySelector("a.channel-button");
      const iframe = card.querySelector("iframe");
      if (!button || !iframe) continue;

      const buttonText = normalize(button.textContent);
      const record = channels.find(({ labels }) =>
        labels.some((label) => buttonText.includes(normalize(label)))
      );
      if (!record) continue; // No modificar las tarjetas que no pertenecen a los 12 canales.

      const video = videos[record.key];
      if (!video || !/^[a-zA-Z0-9_-]{11}$/.test(video.video_id || "")) continue;

      const nextSrc = `https://www.youtube-nocookie.com/embed/${video.video_id}?rel=0`;
      if (iframe.src !== nextSrc) iframe.src = nextSrc;
      iframe.referrerPolicy = "strict-origin-when-cross-origin";
      // Se conserva el título de cada canal y solo se añade el título del video accesible.
      if (typeof video.title === "string" && video.title.trim()) {
        const label = button.textContent.replace(/📺/g, "").trim();
        iframe.title = `${label} — ${video.title}`;
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", applyLatestVideos, { once: true });
  } else {
    applyLatestVideos();
  }
})();
