(function () {
  const PDF_NAMESPACE = "resonance_pdf";

  function loadScript(src, globalName) {
    return new Promise((resolve, reject) => {
      if (globalName && window[globalName]) {
        resolve();
        return;
      }
      const existing = document.querySelector(`script[src="${src}"]`);
      if (existing) {
        existing.addEventListener("load", () => resolve());
        existing.addEventListener("error", () => reject(new Error(`Failed to load ${src}`)));
        return;
      }
      const script = document.createElement("script");
      script.src = src;
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => reject(new Error(`Failed to load ${src}`));
      document.head.appendChild(script);
    });
  }

  function ensurePdfLibs() {
    return Promise.all([
      loadScript(
        "https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js",
        "html2canvas"
      ),
      loadScript(
        "https://cdn.jsdelivr.net/npm/jspdf@2.5.1/dist/jspdf.umd.min.js",
        "jspdf"
      ),
    ]);
  }

  function getElement(id) {
    return document.getElementById(id);
  }

  function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function pruneClone(doc, rootId) {
    if (!rootId) {
      return;
    }
    const root = doc.getElementById(rootId);
    if (!root) {
      return;
    }
    const body = doc.body;
    Array.from(body.children).forEach((child) => {
      if (child !== root) {
        child.remove();
      }
    });
    root.style.position = "absolute";
    root.style.left = "0";
    root.style.top = "0";
    root.style.display = "block";
    root.style.opacity = "1";
    root.style.pointerEvents = "auto";
    root.style.visibility = "visible";
    root.style.transform = "none";
    root.style.margin = "0";
    root.style.width = "720px";
    root.style.minHeight = "1000px";
    const scrollHeight = root.scrollHeight || 0;
    root.style.height = `${Math.max(scrollHeight, 1000)}px`;
    root.style.overflow = "visible";
    root.style.zIndex = "1";
    const pages = root.querySelectorAll(".pdf-page");
    pages.forEach((page) => {
      page.style.width = "720px";
      page.style.minHeight = "900px";
      page.style.height = "auto";
      page.style.overflow = "visible";
      page.style.visibility = "visible";
      page.style.display = "block";
    });
    body.appendChild(root);
  }

  async function captureElement(el, rootId) {
    if (!el || !window.html2canvas) {
      return null;
    }
    return window.html2canvas(el, {
      scale: 1.5,
      useCORS: true,
      backgroundColor: "#05050f",
      scrollY: -window.scrollY,
      ignoreElements: function (element) {
        return element && element.tagName === "VIDEO";
      },
      onclone: function (doc) {
        pruneClone(doc, rootId);
      },
    });
  }

  function waitForImages(rootEl, timeoutMs) {
    const start = Date.now();
    return new Promise((resolve) => {
      function check() {
        const imgs = Array.from(rootEl.querySelectorAll("img"));
        const allReady = imgs.every((img) => img.complete && img.naturalWidth > 0);
        if (allReady) {
          resolve(true);
          return;
        }
        if (Date.now() - start > timeoutMs) {
          resolve(false);
          return;
        }
        requestAnimationFrame(check);
      }
      check();
    });
  }

  function waitForPageReady(pageEl, minHeight, minCards, timeoutMs) {
    const start = Date.now();
    return new Promise((resolve) => {
      function check() {
        const rect = pageEl.getBoundingClientRect();
        const heightOk = rect.height >= minHeight;
        const cards = pageEl.querySelectorAll(".pdf-peak-card").length;
        const cardsOk = minCards ? cards >= minCards : true;
        if (heightOk && cardsOk) {
          resolve(true);
          return;
        }
        if (Date.now() - start > timeoutMs) {
          resolve(false);
          return;
        }
        requestAnimationFrame(check);
      }
      check();
    });
  }

  function waitForPlotlyAfterplot(ids, timeoutMs) {
    const start = Date.now();
    return new Promise((resolve) => {
      if (!window.Plotly) {
        resolve(false);
        return;
      }
      let remaining = ids.length;
      let resolved = false;
      function done() {
        if (!resolved) {
          resolved = true;
          resolve(true);
        }
      }
      ids.forEach((id) => {
        const el = document.getElementById(id);
        if (!el || !el.on) {
          remaining -= 1;
          if (remaining <= 0) {
            done();
          }
          return;
        }
        el.on("plotly_afterplot", () => {
          remaining -= 1;
          if (remaining <= 0) {
            done();
          }
        });
      });
      const timer = setInterval(() => {
        if (Date.now() - start > timeoutMs) {
          clearInterval(timer);
          resolve(false);
        }
      }, 250);
    });
  }

  function isValidCanvas(canvas, minHeight) {
    if (!canvas || canvas.width <= 0 || canvas.height <= 0) {
      return false;
    }
    if (minHeight && canvas.height < minHeight) {
      return false;
    }
    return true;
  }

  async function captureWithRetry(pageEl, rootId, minHeight) {
    let canvas = await captureElement(pageEl, rootId);
    if (isValidCanvas(canvas, minHeight)) {
      return canvas;
    }
    await delay(600);
    canvas = await captureElement(pageEl, rootId);
    return isValidCanvas(canvas, minHeight) ? canvas : null;
  }

  function ensureVisibleRoot(rootEl) {
    const clone = rootEl.cloneNode(true);
    clone.id = `${rootEl.id}-capture`;
    clone.style.position = "absolute";
    clone.style.left = "0";
    clone.style.top = "0";
    clone.style.display = "block";
    clone.style.opacity = "1";
    clone.style.pointerEvents = "none";
    clone.style.visibility = "visible";
    clone.style.transform = "none";
    clone.style.margin = "0";
    clone.style.width = "720px";
    clone.style.minHeight = "1000px";
    const scrollHeight = rootEl.scrollHeight || 0;
    clone.style.height = `${Math.max(scrollHeight, 1000)}px`;
    clone.style.zIndex = "9999";
    document.body.appendChild(clone);
    return clone;
  }

  function cleanupVisibleRoot(clone) {
    if (clone && clone.parentNode) {
      clone.parentNode.removeChild(clone);
    }
  }

  function addCanvasPage(pdf, canvas, pageIndex) {
    if (!canvas) {
      return;
    }
    if (pageIndex > 0) {
      pdf.addPage();
    }
    const pageWidth = pdf.internal.pageSize.getWidth();
    const pageHeight = pdf.internal.pageSize.getHeight();
    const margin = 36;
    const maxWidth = pageWidth - margin * 2;
    const maxHeight = pageHeight - margin * 2;
    const scale = Math.min(maxWidth / canvas.width, maxHeight / canvas.height);
    const imgWidth = canvas.width * scale;
    const imgHeight = canvas.height * scale;
    const imgData = canvas.toDataURL("image/png");
    pdf.addImage(imgData, "PNG", margin, margin, imgWidth, imgHeight);
  }

  function triggerDownload(url, filename) {
    const link = document.createElement("a");
    link.href = url;
    if (filename) {
      link.download = filename;
    }
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }

  async function exportReviewPdf(n_clicks, sessionData, autoDownload, selectedSessionId) {
    if (!n_clicks) {
      return [window.dash_clientside.no_update, window.dash_clientside.no_update];
    }
    try {
      await ensurePdfLibs();
    } catch (err) {
      return ["PDF capture failed — unable to load PDF libraries.", Date.now()];
    }

    const rootId = "rd-review-pdf-root";
    const rootEl = getElement(rootId);
    const page1El = getElement("rd-review-pdf-page-1");
    const page2El = getElement("rd-review-pdf-x");
    const page3El = getElement("rd-review-pdf-q");
    const page4El = getElement("rd-review-pdf-hce-a");
    const page5El = getElement("rd-review-pdf-hce-b");

    if (!rootEl || !page1El || !page2El || !page3El || !page4El || !page5El) {
      return ["PDF capture failed — PDF pages not ready.", Date.now()];
    }

    let visibleClone = null;
    try {
      visibleClone = ensureVisibleRoot(rootEl);
      await waitForPlotlyAfterplot(
        ["rd-review-x-graph", "rd-review-q-graph", "rd-review-hce-graph"],
        4000
      );
      await delay(500);
      await waitForImages(rootEl, 8000);
      await waitForPageReady(page1El, 800, 0, 8000);
      await waitForPageReady(page2El, 800, 1, 8000);
      await waitForPageReady(page3El, 800, 1, 8000);
      await waitForPageReady(page4El, 800, 1, 8000);
      await waitForPageReady(page5El, 800, 1, 8000);

      const minCanvasHeight = 300;
      const page1Canvas = await captureWithRetry(page1El, rootId, minCanvasHeight);
      const page2Canvas = await captureWithRetry(page2El, rootId, minCanvasHeight);
      const page3Canvas = await captureWithRetry(page3El, rootId, minCanvasHeight);
      const page4Canvas = await captureWithRetry(page4El, rootId, minCanvasHeight);
      const page5Canvas = await captureWithRetry(page5El, rootId, minCanvasHeight);

      if (!page1Canvas || !page2Canvas || !page3Canvas || !page4Canvas || !page5Canvas) {
        const fullCanvas = await captureWithRetry(rootEl, rootId, minCanvasHeight);
        if (!fullCanvas) {
          cleanupVisibleRoot(visibleClone);
          return ["PDF capture failed — capture returned empty canvas.", Date.now()];
        }
        const pdf = new window.jspdf.jsPDF("p", "pt", "letter");
        addCanvasPage(pdf, fullCanvas, 0);
        const dataUri = pdf.output("datauristring");
        if (!dataUri || !dataUri.startsWith("data:application/pdf")) {
          cleanupVisibleRoot(visibleClone);
          return ["PDF capture failed — invalid PDF data.", Date.now()];
        }
        const sessionId = (sessionData && sessionData.session_id) || "session";
        const filename = `review_snapshot_${sessionId}.pdf`;
        const response = await fetch("/resonance/export-review", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            session_id: sessionId,
            filename: filename,
            data: dataUri,
          }),
        });
        if (!response.ok) {
          cleanupVisibleRoot(visibleClone);
          return ["PDF capture failed — server save error.", Date.now()];
        }
        const payload = await response.json();
        if (!payload || !payload.ok) {
          cleanupVisibleRoot(visibleClone);
          return ["PDF capture failed — server rejected PDF.", Date.now()];
        }
        if (autoDownload) {
          const url = `/resonance/export/${payload.filename}?session_id=${encodeURIComponent(
            sessionId
          )}`;
          triggerDownload(url, payload.filename);
        }
        cleanupVisibleRoot(visibleClone);
        return [`PDF saved: ${payload.filename}`, Date.now()];
      }

      const pdf = new window.jspdf.jsPDF("p", "pt", "letter");
      addCanvasPage(pdf, page1Canvas, 0);
      addCanvasPage(pdf, page2Canvas, 1);
      addCanvasPage(pdf, page3Canvas, 2);
      addCanvasPage(pdf, page4Canvas, 3);
      addCanvasPage(pdf, page5Canvas, 4);

      const sessionId =
        selectedSessionId || (sessionData && sessionData.session_id) || "session";
      const filename = `review_snapshot_${sessionId}.pdf`;
      const dataUri = pdf.output("datauristring");
      if (
        !dataUri ||
        !dataUri.startsWith("data:application/pdf") ||
        dataUri.length < 1000 ||
        pdf.getNumberOfPages() < 5
      ) {
        return ["PDF capture failed — invalid PDF output.", Date.now()];
      }

      const response = await fetch("/resonance/export-review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessionId,
          filename: filename,
          data: dataUri,
        }),
      });
      if (!response.ok) {
        return ["PDF capture failed — server save error.", Date.now()];
      }
      const payload = await response.json();
      if (!payload || !payload.ok) {
        return ["PDF capture failed — server rejected PDF.", Date.now()];
      }
      if (autoDownload) {
        const url = `/resonance/export/${payload.filename}?session_id=${encodeURIComponent(
          sessionId
        )}`;
        triggerDownload(url, payload.filename);
      }
      cleanupVisibleRoot(visibleClone);
      return [`PDF saved: ${payload.filename}`, Date.now()];
    } catch (err) {
      return ["PDF capture failed — unexpected error.", Date.now()];
    } finally {
      cleanupVisibleRoot(visibleClone);
    }
  }

  window.dash_clientside = Object.assign({}, window.dash_clientside, {
    [PDF_NAMESPACE]: {
      exportReviewPdf: exportReviewPdf,
    },
  });
})();
