const API_URL = "/api/web/inventario";
const API_CATEGORIAS = "/api/web/categorias";
const API_HOME_CONFIG = "/api/web/home-config";

let nombreEmpresaGlobal = "Tienda";
let r2PublicBaseUrl = (
    window.R2_PUBLIC_BASE_URL ||
    document.currentScript?.dataset?.r2PublicUrl ||
    document.querySelector('script[src*="tienda"]')?.dataset?.r2PublicUrl ||
    ""
).trim().replace(/\/+$/, "");

function construirSvgFallback(texto = nombreEmpresaGlobal) {
    const etiqueta = String(texto || "Tienda").replace(/[<>&"]/g, "");
    return `data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='120' height='120' viewBox='0 0 120 120'><rect width='100%' height='100%' fill='%23141417'/><text x='50%' y='50%' dominant-baseline='middle' text-anchor='middle' fill='%23a3a3a3' font-size='12'>${etiqueta}</text></svg>`;
}

let productos = [];
let productosFiltrados = [];
let categoriasOficiales = [];
let productoSeleccionado = null;
let tallaSeleccionada = "";
let colorSeleccionado = "";
let cantidadSeleccionada = 1;
let carrito = [];
let categoriaSeleccionadaActual = "INICIO";
let whatsappUrlGlobal = "";

let esPlanAcumulativoActivo = false;
let currentSlide = 0;
let slideInterval = null;
let cotizacionActivaCliente = null;

document.addEventListener("DOMContentLoaded", () => {
    renderizarSliderInicialSeguro();
    inicializarTienda();
    engancharBusquedaClientePorRuc();
});

document.addEventListener("click", (e) => {
    const menu = document.getElementById("menu-mobile-puntos");
    const btn = document.getElementById("btn-menu-mobile-puntos");
    if (!menu || !btn || menu.classList.contains("hidden")) return;
    if (!menu.contains(e.target) && !btn.contains(e.target)) {
        menu.classList.add("hidden");
    }
});

function toggleMenuMobilePuntos() {
    const menu = document.getElementById("menu-mobile-puntos");
    if (menu) menu.classList.toggle("hidden");
}

function cerrarMenuMobilePuntos() {
    const menu = document.getElementById("menu-mobile-puntos");
    if (menu) menu.classList.add("hidden");
}

function renderizarSliderInicialSeguro() {
    const sliderContainer = document.getElementById('hero-slider-container');
    const dotsContainer = document.getElementById('hero-dots-container');
    if (!sliderContainer) return;

    const fallbackSvg = construirSvgFallback();
    const slideInicial = {
        tag: "Catálogo Activo",
        titulo: "Calidad y Respaldo en Cada Pedido",
        descripcion: "Explora nuestras categorías, ofertas y novedades con envío a todo el país.",
        btn_texto: "Ver Catálogo →",
        imagen: "./logo.png"
    };

    sliderContainer.innerHTML = `
        <div class="hero-slide absolute inset-0 opacity-100 transition-opacity duration-700 ease-in-out bg-neutral-900">
            <img src="${slideInicial.imagen}" onerror="this.onerror=null; this.src='${fallbackSvg}'" class="w-full h-full object-contain sm:object-cover opacity-50" alt="${slideInicial.titulo}">
            <div class="absolute inset-0 bg-gradient-to-r from-neutral-950/95 via-neutral-950/75 to-transparent flex items-center p-4 sm:p-10">
                <div class="max-w-lg text-white space-y-1.5 sm:space-y-2">
                    <span class="bg-orange-600 text-white text-[10px] sm:text-xs font-extrabold px-2.5 py-0.5 rounded-full uppercase tracking-wider inline-block">${slideInicial.tag}</span>
                    <h2 class="text-lg sm:text-4xl font-extrabold tracking-tight leading-tight">${slideInicial.titulo}</h2>
                    <p class="text-xs sm:text-sm text-neutral-200 line-clamp-2 sm:line-clamp-none">${slideInicial.descripcion}</p>
                    <button onclick="filtrarCategoria('TODAS')" class="mt-1 inline-block bg-orange-600 hover:bg-orange-500 text-white font-bold text-xs sm:text-sm px-3.5 py-1.5 sm:px-4 sm:py-2 rounded-xl transition shadow-md cursor-pointer">${slideInicial.btn_texto}</button>
                </div>
            </div>
        </div>
    `;
    if (dotsContainer) dotsContainer.innerHTML = "";
}

async function inicializarTienda() {
    await cargarConfiguracionEmpresa();
    await cargarSeccionInicio();
    await cargarInventario();
    irAInicio();
    actualizarBotonCuentaNav();
    await sincronizarDescuentoClienteLogueado();
}

function iniciarHeroSlider() {
    if (slideInterval) clearInterval(slideInterval);
    const slides = document.querySelectorAll('.hero-slide');
    if (slides.length <= 1) return;
    slideInterval = setInterval(() => { siguienteSlide(); }, 3500);
}

function siguienteSlide() {
    const slides = document.querySelectorAll('.hero-slide');
    if (!slides.length) return;
    currentSlide = (currentSlide + 1) % slides.length;
    mostrarSlide(currentSlide);
}

function irASlide(index) {
    currentSlide = index;
    mostrarSlide(currentSlide);
    iniciarHeroSlider();
}

function mostrarSlide(index) {
    const slides = document.querySelectorAll('.hero-slide');
    const dots = document.querySelectorAll('.hero-dot');
    if (!slides.length) return;

    slides.forEach((slide, i) => {
        if (i === index) {
            slide.classList.remove('opacity-0');
            slide.classList.add('opacity-100');
        } else {
            slide.classList.remove('opacity-100');
            slide.classList.add('opacity-0');
        }
    });

    dots.forEach((dot, i) => {
        if (i === index) {
            dot.classList.remove('bg-white/40', 'opacity-60');
            dot.classList.add('bg-orange-500', 'opacity-100');
        } else {
            dot.classList.remove('bg-orange-500', 'opacity-100');
            dot.classList.add('bg-white/40', 'opacity-60');
        }
    });
}

async function cargarSeccionInicio() {
    const container = document.getElementById('secciones-intro-container');
    if (!container) return;
    try {
        await cargarConfiguracionHomeDinamica();
    } catch (err) {
        console.error("Error al cargar la estructura del home:", err);
    }
}

async function cargarConfiguracionHomeDinamica() {
    const fallbackSvg = construirSvgFallback();
    const slidesDefault = [
        { tag: "Nueva Colección", titulo: "Calidad y Estilo en Cada Detalle", descripcion: "Descubre nuestra selección destacada con disponibilidad inmediata.", btn_texto: "Ver Colección →", imagen: "./logo.png" }
    ];

    let slidesUsar = slidesDefault;
    let dataGlobal = {};

    try {
        const res = await fetch(API_HOME_CONFIG);
        if (res.ok) {
            dataGlobal = await res.json();
            if (dataGlobal.sec05 && typeof dataGlobal.sec05 === 'object') {
                let slidesDinamicos = [];
                for (let i = 1; i <= 4; i++) {
                    const slide = dataGlobal.sec05[`slide${i}`];
                    if (slide && slide.titulo) {
                        let rawImg = slide.imagen || "";
                        let imgUrl = rawImg ? obtenerRutaImagenProducto(rawImg) : "./logo.png";
                        slidesDinamicos.push({
                            tag: slide.tag || "Colección",
                            titulo: slide.titulo,
                            descripcion: slide.descripcion || "",
                            btn_texto: slide.btn_texto || "Ver Colección →",
                            imagen: imgUrl
                        });
                    }
                }
                if (slidesDinamicos.length > 0) slidesUsar = slidesDinamicos;
            }
        }
    } catch (e) {
        console.warn("Usando slider por defecto.");
    }

    let slidesHtml = '';
    let dotsHtml = '';

    slidesUsar.forEach((slide, idx) => {
        let isActive = idx === 0 ? 'opacity-100' : 'opacity-0';
        slidesHtml += `
            <div class="hero-slide absolute inset-0 ${isActive} transition-opacity duration-700 ease-in-out bg-neutral-900">
                <img src="${slide.imagen}" onerror="this.onerror=null; this.src='${fallbackSvg}'" class="w-full h-full object-cover" alt="${slide.titulo}">
                <div class="absolute inset-0 bg-gradient-to-r from-neutral-950/95 via-neutral-950/75 to-transparent flex items-center p-4 sm:p-10">
                    <div class="max-w-lg text-white space-y-1.5 sm:space-y-2">
                        <span class="bg-orange-600 text-white text-[10px] sm:text-xs font-extrabold px-2.5 py-0.5 rounded-full uppercase tracking-wider inline-block">${slide.tag}</span>
                        <h2 class="text-lg sm:text-4xl font-extrabold tracking-tight leading-tight">${slide.titulo}</h2>
                        <p class="text-xs sm:text-sm text-neutral-200 line-clamp-2 sm:line-clamp-none">${slide.descripcion}</p>
                        <button onclick="filtrarCategoria('TODAS')" class="mt-1 inline-block bg-orange-600 hover:bg-orange-500 text-white font-bold text-xs sm:text-sm px-3.5 py-1.5 sm:px-4 sm:py-2 rounded-xl transition shadow-md cursor-pointer">${slide.btn_texto}</button>
                    </div>
                </div>
            </div>
        `;
        if (slidesUsar.length > 1) {
            dotsHtml += `<button onclick="irASlide(${idx})" class="hero-dot w-2.5 h-2.5 rounded-full ${idx === 0 ? 'bg-orange-500 opacity-100' : 'bg-white/40 opacity-60'} transition-all cursor-pointer"></button>`;
        }
    });

    const sliderContainer = document.getElementById('hero-slider-container');
    const dotsContainer = document.getElementById('hero-dots-container');
    if (sliderContainer) sliderContainer.innerHTML = slidesHtml;
    if (dotsContainer) dotsContainer.innerHTML = dotsHtml;
    iniciarHeroSlider();

    if (dataGlobal.sec1) {
        const s1 = dataGlobal.sec1;
        if (document.getElementById('sec1-titulo')) document.getElementById('sec1-titulo').innerText = s1.titulo || "HISTORIA";
        if (document.getElementById('sec1-subtitulo')) document.getElementById('sec1-subtitulo').innerText = s1.subtitulo || "";
        if (document.getElementById('sec1-p1')) document.getElementById('sec1-p1').innerText = s1.parrafo1 || "";
        if (document.getElementById('sec1-p2')) document.getElementById('sec1-p2').innerText = s1.parrafo2 || "";
        if (document.getElementById('sec1-p3')) document.getElementById('sec1-p3').innerText = s1.parrafo3 || "";

        const mediaName = s1.multimedia || "banner_historia.jpg";
        const mediaUrl = obtenerRutaImagenProducto(mediaName);
        const mediaBox = document.getElementById('historia-media-box');
        const imgElem = document.getElementById('home-historia-img');
        const vidElem = document.getElementById('home-historia-video');
        const sourceElem = document.getElementById('home-historia-video-source');

        if (mediaBox) mediaBox.style.display = 'flex';

        if (mediaName.endsWith('.mp4')) {
            if (imgElem) imgElem.style.display = 'none';
            if (vidElem && sourceElem) { sourceElem.src = mediaUrl; vidElem.style.display = 'block'; vidElem.load(); }
        } else {
            if (vidElem) vidElem.style.display = 'none';
            if (imgElem) {
                imgElem.onerror = function() {
                    if (mediaBox) mediaBox.style.display = 'none';
                };
                imgElem.src = mediaUrl;
                imgElem.style.display = 'block';
            }
        }
    }

    if (dataGlobal.sec2) {
        const s2 = dataGlobal.sec2;
        const igContainer = document.getElementById('instagram-embed-container');
        if (igContainer && s2.instagram_embed) {
            igContainer.innerHTML = s2.instagram_embed;
            if (window.instgrm) window.instgrm.Embeds.process();
        }
        const tkBtn = document.getElementById('sec2-tk-btn');
        if (tkBtn && s2.tiktok_url) tkBtn.href = s2.tiktok_url;
    }

    if (dataGlobal.sec3) {
        for (let i = 1; i <= 3; i++) {
            const card = dataGlobal.sec3[`card${i}`];
            if (!card) continue;
            if (document.getElementById(`pub${i}-tag`)) document.getElementById(`pub${i}-tag`).innerText = card.tag || "";
            if (document.getElementById(`pub${i}-titulo`)) document.getElementById(`pub${i}-titulo`).innerText = card.titulo || "";
            if (document.getElementById(`pub${i}-desc`)) document.getElementById(`pub${i}-desc`).innerText = card.descripcion || "";
            if (document.getElementById(`pub${i}-link`)) document.getElementById(`pub${i}-link`).innerText = card.link_texto || "Ver más →";

            const pubMedia = card.multimedia || `publi_${i}.jpg`;
            const pubUrl = obtenerRutaImagenProducto(pubMedia);
            const pubImg = document.getElementById(`pub${i}-img`);
            const pubVid = document.getElementById(`pub${i}-video`);
            const pubSource = document.getElementById(`pub${i}-video-source`);

            if (pubMedia.endsWith('.mp4')) {
                if (pubImg) pubImg.style.display = 'none';
                if (pubVid && pubSource) { pubSource.src = pubUrl; pubVid.style.display = 'block'; pubVid.load(); }
            } else {
                if (pubVid) pubVid.style.display = 'none';
                if (pubImg) {
                    pubImg.onerror = function() {
                        this.style.display = 'none';
                    };
                    pubImg.src = pubUrl;
                    pubImg.style.display = 'block';
                }
            }
        }
    }
}

async function cargarConfiguracionEmpresa() {
    try {
        const res = await fetch("/config/empresa");
        if (res.ok) {
            const data = await res.json();
            if (data.nombre) {
                nombreEmpresaGlobal = data.nombre;
                document.title = data.nombre;
                if (document.getElementById("footer-nombre-empresa")) {
                    document.getElementById("footer-nombre-empresa").innerText = data.nombre;
                }
                if (document.getElementById("footer-copyright")) {
                    document.getElementById("footer-copyright").innerText = `© ${new Date().getFullYear()} ${data.nombre}. Todos los derechos reservados.`;
                }
            }
            if (data.r2_public_url) {
                r2PublicBaseUrl = String(data.r2_public_url).trim().replace(/\/+$/, "");
            }
            if (data.telefono_whatsapp) {
                const phoneClean = String(data.telefono_whatsapp).replace(/[^0-9]/g, "");
                if (phoneClean) whatsappUrlGlobal = `https://wa.me/${phoneClean}`;
            }
            if (data.redes) {
                if (data.redes.whatsapp) whatsappUrlGlobal = data.redes.whatsapp;
                if (document.getElementById("footer-instagram") && data.redes.instagram) document.getElementById("footer-instagram").href = data.redes.instagram;
                if (document.getElementById("footer-facebook") && data.redes.facebook) document.getElementById("footer-facebook").href = data.redes.facebook;
                if (document.getElementById("footer-tiktok") && data.redes.tiktok) document.getElementById("footer-tiktok").href = data.redes.tiktok;
                if (document.getElementById("footer-whatsapp") && whatsappUrlGlobal) document.getElementById("footer-whatsapp").href = whatsappUrlGlobal;
            }
            if (document.getElementById("footer-direccion")) document.getElementById("footer-direccion").innerText = data.direccion || "";
            if (document.getElementById("footer-telefono")) document.getElementById("footer-telefono").innerText = data.telefono_whatsapp || "";
            if (document.getElementById("footer-correo")) document.getElementById("footer-correo").innerText = data.correo || "";
        }
    } catch (e) { console.warn("Error cargando configuración de empresa."); }
}

async function cargarInventario() {
    try {
        const [resProductos, resCategorias] = await Promise.allSettled([fetch(API_URL), fetch(API_CATEGORIAS)]);
        productos = (resProductos.status === 'fulfilled' && resProductos.value.ok) ? await resProductos.value.json() : [];
        categoriasOficiales = (resCategorias.status === 'fulfilled' && resCategorias.value.ok) ? await resCategorias.value.json() : [];
    } catch (e) {
        productos = [];
        categoriasOficiales = [];
    }
    productosFiltrados = [...productos];
    cargarCategoriasWeb();
    renderizarNovedadesEnHome();
}

function obtenerRutaImagenProducto(imagenUrl) {
    const fallbackSvg = construirSvgFallback();
    if (!imagenUrl) return fallbackSvg;
    let urlLimpia = String(imagenUrl).trim();
    if (urlLimpia === "" || urlLimpia === "/logo.png" || urlLimpia === "logo.png" || urlLimpia === "./logo.png") return fallbackSvg;

    if (urlLimpia.startsWith("http://") || urlLimpia.startsWith("https://")) {
        return urlLimpia;
    }

    if (urlLimpia.startsWith("./") || urlLimpia.startsWith("/")) {
        return urlLimpia;
    }

    if (r2PublicBaseUrl && (urlLimpia.includes("/") || urlLimpia.includes("categorias") || urlLimpia.includes("productos"))) {
        return `${r2PublicBaseUrl}/${urlLimpia.replace(/^\/+/, "")}`;
    }

    return `./${urlLimpia.split('/').pop().trim()}`;
}

function cargarCategoriasWeb() {
    const contenedor = document.getElementById("categorias-scroll");
    const dropdownContainer = document.getElementById("dropdown-categorias-dinamico");
    const mobileCatContainer = document.getElementById("mobile-categorias-dinamico");
    const fallbackSvg = construirSvgFallback();

    let htmlScroll = `
        <button onclick="filtrarCategoria('TODAS')" id="btn-cat-INICIO" class="btn-categoria flex flex-col items-center shrink-0 focus:outline-none cursor-pointer group w-20">
            <div class="circle-cat w-14 h-14 rounded-full overflow-hidden border-2 border-neutral-700 group-hover:border-orange-500 p-0.5 transition-all shadow-xs bg-neutral-900 flex items-center justify-center shrink-0">
                <img src="./cat-todas.jpg" onerror="this.onerror=null; this.src='${fallbackSvg}'" class="w-full h-full object-cover rounded-full" alt="Todas">
            </div>
            <span class="text-xs font-bold text-neutral-300 group-hover:text-orange-400 mt-1.5 uppercase tracking-tight text-center leading-tight line-clamp-2 w-full">Todas</span>
        </button>
    `;

    let htmlDropdown = `
        <a href="#inicio" onclick="irAInicio()" class="block px-4 py-2.5 text-sm hover:bg-neutral-800 text-neutral-200 hover:text-orange-400 font-medium">🏠 Inicio / Bienvenida</a>
        <a href="#catalogo" onclick="filtrarCategoria('TODAS')" class="block px-4 py-2.5 text-sm hover:bg-neutral-800 text-neutral-200 hover:text-orange-400 font-medium">✨ Ver Todo el Catálogo</a>
        <div class="border-t border-neutral-800 my-1"></div>
    `;

    let htmlMobileCats = ``;

    if (Array.isArray(categoriasOficiales)) {
        categoriasOficiales.forEach(catObj => {
            const nombreCat = catObj.nombre || catObj.categoria;
            if (!nombreCat) return;
            let imgCat = obtenerRutaImagenProducto(catObj.imagen_url || catObj.imagen || "");

            htmlScroll += `
                <button onclick="filtrarCategoria('${nombreCat}')" id="btn-cat-${nombreCat}" class="btn-categoria flex flex-col items-center shrink-0 focus:outline-none cursor-pointer group w-20">
                    <div class="circle-cat w-14 h-14 rounded-full overflow-hidden border-2 border-neutral-700 group-hover:border-orange-500 p-0.5 transition-all shadow-xs bg-neutral-900 flex items-center justify-center shrink-0">
                        <img src="${imgCat}" onerror="this.onerror=null; this.src='${fallbackSvg}'" class="w-full h-full object-cover rounded-full" alt="${nombreCat}">
                    </div>
                    <span class="text-xs font-bold text-neutral-300 group-hover:text-orange-400 mt-1.5 uppercase tracking-tight text-center leading-tight line-clamp-2 w-full">${nombreCat}</span>
                </button>
            `;
            htmlDropdown += `<a href="#catalogo" onclick="filtrarCategoria('${nombreCat}')" class="block px-4 py-2.5 text-sm hover:bg-neutral-800 text-neutral-200 hover:text-orange-400 font-medium">${nombreCat}</a>`;
            htmlMobileCats += `<button onclick="filtrarCategoria('${nombreCat}'); cerrarMenuMobilePuntos();" class="w-full text-left px-3 py-2 rounded-xl text-sm font-medium text-neutral-300 hover:bg-neutral-900 hover:text-orange-400 cursor-pointer">${nombreCat}</button>`;
        });
    }

    if (contenedor) contenedor.innerHTML = htmlScroll;
    if (dropdownContainer) dropdownContainer.innerHTML = htmlDropdown;
    if (mobileCatContainer) mobileCatContainer.innerHTML = htmlMobileCats;
}

function generarHTMLTarjetaProducto(p) {
    const fallbackSvg = construirSvgFallback();
    const variantes = p.variantes || [];
    let preciosTextoHtml = "";

    if (variantes.length > 0) {
        const preciosOriginales = variantes.map(v => Number(v.precio || 0));
        const preciosFinales = variantes.map(v => Number(v.precio_final !== undefined ? v.precio_final : v.precio || 0));
        const tieneDescuento = variantes.some(v => Number(v.descuento_porcentaje || 0) > 0) || Number(p.descuento_oferta || 0) > 0;

        const minOrig = Math.min(...preciosOriginales);
        const maxOrig = Math.max(...preciosOriginales);
        const minFinal = Math.min(...preciosFinales);
        const maxFinal = Math.max(...preciosFinales);

        if (tieneDescuento) {
            preciosTextoHtml = minFinal === maxFinal
                ? `<div class="flex flex-wrap items-center gap-1.5"><span class="text-xs text-neutral-500 line-through">$${minOrig.toFixed(2)}</span><span class="text-sm font-black text-orange-400">$${minFinal.toFixed(2)}</span></div>`
                : `<div class="flex flex-wrap items-center gap-1"><span class="text-xs text-neutral-500 line-through">$${minOrig.toFixed(2)}</span><span class="text-sm font-black text-orange-400">$${minFinal.toFixed(2)} - $${maxFinal.toFixed(2)}</span></div>`;
        } else {
            preciosTextoHtml = minOrig === maxOrig
                ? `<span class="text-sm sm:text-base font-black text-white">$${minOrig.toFixed(2)}</span>`
                : `<span class="text-sm sm:text-base font-black text-white">$${minOrig.toFixed(2)} - $${maxOrig.toFixed(2)}</span>`;
        }
    } else {
        preciosTextoHtml = `<span class="text-sm sm:text-base font-black text-white">$0.00</span>`;
    }

    const coloresUnicos = variantes.length > 0 ? [...new Set(variantes.map(v => v.color))].join(", ") : "Variados";
    let badgePromo = '';
    if (p.en_liquidacion) badgePromo = `<span class="absolute top-2.5 left-2.5 bg-orange-600 text-white text-xs font-black px-2.5 py-0.5 rounded-full shadow-md">🔥 LIQUIDACIÓN</span>`;
    else if (p.en_oferta) badgePromo = `<span class="absolute top-2.5 left-2.5 bg-sky-500 text-neutral-950 text-xs font-black px-2.5 py-0.5 rounded-full shadow-md">🏷️ OFERTA</span>`;
    else if (p.es_nuevo) badgePromo = `<span class="absolute top-2.5 left-2.5 bg-amber-500 text-neutral-950 text-xs font-black px-2.5 py-0.5 rounded-full shadow-md">✨ NUEVO</span>`;

    const imgSrc = obtenerRutaImagenProducto(p.imagen_url);

    return `
        <div class="bg-neutral-900 border border-neutral-800 hover:border-orange-500/60 rounded-2xl overflow-hidden shadow-md hover:shadow-xl transition flex flex-col justify-between group">
            <div class="relative bg-neutral-950 h-44 sm:h-60 w-full flex items-center justify-center p-3 overflow-hidden">
                ${badgePromo}
                <img src="${imgSrc}" onerror="this.onerror=null; this.src='${fallbackSvg}'" class="w-full h-full object-contain group-hover:scale-105 transition-all duration-300" alt="${p.nombre}">
                <span class="hidden sm:inline-block absolute top-2.5 right-2.5 bg-neutral-900/90 border border-neutral-700 text-neutral-200 text-xs font-bold px-2.5 py-0.5 rounded-full backdrop-blur-xs">${variantes.length} Opciones</span>
            </div>
            <div class="p-3 sm:p-4 flex-1 flex flex-col justify-between gap-2">
                <div>
                    <span class="text-xs font-bold text-sky-400 tracking-wider uppercase block truncate mb-0.5">${p.categoria}</span>
                    <h3 class="text-xs sm:text-sm font-bold text-white line-clamp-2 leading-snug mb-1">${p.nombre}</h3>
                    <p class="text-xs text-neutral-400 line-clamp-1">Colores: <span class="font-medium text-neutral-200">${coloresUnicos}</span></p>
                </div>
                <div class="pt-2.5 border-t border-neutral-800 flex items-center justify-between gap-2">
                    <div class="min-w-0">
                        <span class="text-xs text-neutral-400 block">Precio</span>
                        ${preciosTextoHtml}
                    </div>
                    <button onclick="abrirModal(${p.id})" class="bg-orange-600 hover:bg-orange-500 text-white font-bold text-xs px-3 py-2 rounded-xl transition shadow-xs cursor-pointer shrink-0">Ver</button>
                </div>
            </div>
        </div>
    `;
}

function renderizarCatalogo() {
    const container = document.getElementById("catalog-container");
    const contadorElem = document.getElementById("total-productos");
    if (!container) return;
    if (contadorElem) contadorElem.innerText = `${productosFiltrados.length} modelos`;

    if (productosFiltrados.length === 0) {
        container.innerHTML = `<div class="col-span-full text-center py-12 text-neutral-400 text-sm">No encontramos modelos en esta categoría.</div>`;
    } else {
        container.innerHTML = productosFiltrados.map(p => generarHTMLTarjetaProducto(p)).join('');
    }
}

function irAInicio() {
    categoriaSeleccionadaActual = 'INICIO';

    const introContainer = document.getElementById('secciones-intro-container');
    if (introContainer) introContainer.style.display = 'block';

    const catalogoSec = document.getElementById('catalogo');
    if (catalogoSec) catalogoSec.style.display = 'none';

    const barraCategoriasSec = document.getElementById('barra-categorias-secundaria');
    if (barraCategoriasSec) barraCategoriasSec.classList.add('hidden');

    renderizarNovedadesEnHome();
    iniciarHeroSlider();
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

function renderizarNovedadesEnHome() {
    let contenedorDestacados = document.getElementById('home-destacados-home');

    if (!contenedorDestacados) {
        const seccionesIntro = document.querySelectorAll('#secciones-intro-container > section');
        const seccionPublicidad = seccionesIntro[seccionesIntro.length - 1];

        if (seccionPublicidad) {
            contenedorDestacados = document.createElement('section');
            contenedorDestacados.id = 'home-destacados-home';
            contenedorDestacados.className = 'max-w-7xl mx-auto px-3 sm:px-6 lg:px-8 pt-2';
            seccionPublicidad.parentNode.insertBefore(contenedorDestacados, seccionPublicidad);
        }
    }

    if (!contenedorDestacados) return;

    const destacados = productos.filter(p => p.en_oferta || p.es_nuevo || p.en_liquidacion).slice(0, 6);

    if (destacados.length === 0) {
        contenedorDestacados.innerHTML = '';
        return;
    }

    let htmlCards = destacados.map(p => generarHTMLTarjetaProducto(p)).join('');

    contenedorDestacados.innerHTML = `
        <div class="mb-3 pb-2 border-b border-neutral-800 flex items-center justify-between gap-2">
            <div>
                <span class="text-orange-500 font-bold text-[11px] uppercase tracking-wider">Colección Exclusiva</span>
                <h3 class="text-base sm:text-xl font-black text-white">✨ Novedades y Promociones Destacadas</h3>
            </div>
            <button onclick="filtrarCategoria('TODAS')" class="text-xs sm:text-sm font-bold text-sky-400 hover:text-orange-400 transition cursor-pointer shrink-0">Ver catálogo →</button>
        </div>
        <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3 sm:gap-4">
            ${htmlCards}
        </div>
    `;
}

function filtrarCategoria(cat) {
    categoriaSeleccionadaActual = cat;
    const tituloCatElem = document.getElementById("titulo-categoria");
    const introContainer = document.getElementById("secciones-intro-container");
    const catalogoSec = document.getElementById("catalogo");

    if (cat === 'INICIO' || cat === 'HOME') {
        irAInicio();
        return;
    }

    if (introContainer) introContainer.style.display = 'none';
    if (catalogoSec) catalogoSec.style.display = 'block';

    const barraCategoriasSec = document.getElementById('barra-categorias-secundaria');
    if (barraCategoriasSec) barraCategoriasSec.classList.remove('hidden');

    if (cat === 'TODAS') {
        if (tituloCatElem) tituloCatElem.innerText = "Todos los Productos Disponibles";
        productosFiltrados = [...productos];
    } else {
        if (cat === 'LIQUIDACION') {
            if (tituloCatElem) tituloCatElem.innerText = "🔥 Productos en Liquidación";
            productosFiltrados = productos.filter(p => p.en_liquidacion === true);
        } else if (cat === 'OFERTAS') {
            if (tituloCatElem) tituloCatElem.innerText = "🏷️ Productos en Oferta Especial";
            productosFiltrados = productos.filter(p => p.en_oferta === true);
        } else if (cat === 'NEW') {
            if (tituloCatElem) tituloCatElem.innerText = "✨ Nuevos Modelos (New)";
            productosFiltrados = productos.filter(p => p.es_nuevo === true);
        } else {
            if (tituloCatElem) tituloCatElem.innerText = `Colección: ${cat}`;
            productosFiltrados = productos.filter(p => (p.categoria || '').toUpperCase().trim() === cat.toUpperCase().trim());
        }
    }

    renderizarCatalogo();
    renderizarSeccionesSecundariasCategoria(cat);

    if (catalogoSec) catalogoSec.scrollIntoView({ behavior: 'smooth' });
}

function renderizarSeccionesSecundariasCategoria(catSeleccionada) {
    let contenedor = document.getElementById("secciones-secundarias-container");
    const catalogoSec = document.getElementById("catalogo");

    if (!contenedor && catalogoSec) {
        contenedor = document.createElement("div");
        contenedor.id = "secciones-secundarias-container";
        catalogoSec.appendChild(contenedor);
    }
    if (!contenedor) return;

    let htmlSecundario = '';

    if (catSeleccionada !== 'TODAS') {
        const productosNuevos = productos.filter(p => p.es_nuevo === true);
        const productosOfertas = productos.filter(p => p.en_oferta === true || p.en_liquidacion === true);

        if (catSeleccionada !== 'NEW' && productosNuevos.length > 0) {
            htmlSecundario += `
                <div class="mt-6 pt-4 border-t border-neutral-800">
                    <div class="flex items-center justify-between mb-4">
                        <div>
                            <span class="text-amber-400 font-bold text-xs uppercase tracking-wider">✨ Recién Llegados</span>
                            <h3 class="text-base sm:text-lg font-black text-white">Lo Nuevo de ${nombreEmpresaGlobal}</h3>
                        </div>
                    </div>
                    <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3 sm:gap-4">
                        ${productosNuevos.map(p => generarHTMLTarjetaProducto(p)).join('')}
                    </div>
                </div>
            `;
        }

        if (catSeleccionada !== 'OFERTAS' && catSeleccionada !== 'LIQUIDACION' && productosOfertas.length > 0) {
            htmlSecundario += `
                <div class="mt-6 pt-4 border-t border-neutral-800">
                    <div class="flex items-center justify-between mb-4">
                        <div>
                            <span class="text-sky-400 font-bold text-xs uppercase tracking-wider">🏷️ Descuentos Especiales</span>
                            <h3 class="text-base sm:text-lg font-black text-white">Productos en Oferta</h3>
                        </div>
                    </div>
                    <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3 sm:gap-4">
                        ${productosOfertas.map(p => generarHTMLTarjetaProducto(p)).join('')}
                    </div>
                </div>
            `;
        }
    }

    const secPublicidadOriginal = document.querySelector('#secciones-intro-container section:last-child');
    if (secPublicidadOriginal) {
        htmlSecundario += `
            <div class="mt-6 pt-4 border-t border-neutral-800">
                ${secPublicidadOriginal.outerHTML}
            </div>
        `;
    }

    contenedor.innerHTML = htmlSecundario;
}

function scrollCategorias(distancia) {
    const contenedor = document.getElementById("categorias-scroll");
    if (contenedor) contenedor.scrollBy({ left: distancia, behavior: 'smooth' });
}

function ejecutarFiltroBusqueda(texto) {
    const query = String(texto || "").toLowerCase();
    if (query.trim() !== "") filtrarCategoria('TODAS');
    productosFiltrados = productos.filter(p =>
        (p.nombre || "").toLowerCase().includes(query) ||
        (p.categoria || "").toLowerCase().includes(query) ||
        (p.variantes && p.variantes.some(v => (v.sku || "").toLowerCase().includes(query)))
    );
    renderizarCatalogo();
}

function buscarProducto() {
    const inputBusqueda = document.getElementById("input-busqueda");
    const inputMobile = document.getElementById("input-busqueda-mobile");
    if (!inputBusqueda) return;
    if (inputMobile) inputMobile.value = inputBusqueda.value;
    ejecutarFiltroBusqueda(inputBusqueda.value);
}

function buscarProductoMobile() {
    const inputMobile = document.getElementById("input-busqueda-mobile");
    const inputDesktop = document.getElementById("input-busqueda");
    if (!inputMobile) return;
    if (inputDesktop) inputDesktop.value = inputMobile.value;
    ejecutarFiltroBusqueda(inputMobile.value);
}

function abrirModal(productoId) {
    productoSeleccionado = productos.find(p => p.id === productoId);
    if (!productoSeleccionado) return;
    const fallbackSvg = construirSvgFallback();

    const variantes = productoSeleccionado.variantes || [];
    const tallas = [...new Set(variantes.map(v => v.talla))];

    tallaSeleccionada = tallas[0] || "ÚNICA";

    const coloresDisponiblesParaTalla = [...new Set(variantes.filter(v => v.talla === tallaSeleccionada).map(v => v.color))];
    colorSeleccionado = coloresDisponiblesParaTalla[0] || variantes[0]?.color || "ÚNICO";
    cantidadSeleccionada = 1;

    let listaMedia = [];
    if (productoSeleccionado.imagen_url) listaMedia.push({ tipo: 'img', url: productoSeleccionado.imagen_url });
    if (productoSeleccionado.imagen_1) listaMedia.push({ tipo: 'img', url: productoSeleccionado.imagen_1 });
    if (productoSeleccionado.imagen_2) listaMedia.push({ tipo: 'img', url: productoSeleccionado.imagen_2 });
    if (productoSeleccionado.imagen_3) listaMedia.push({ tipo: 'img', url: productoSeleccionado.imagen_3 });
    if (productoSeleccionado.video_url) listaMedia.push({ tipo: 'video', url: productoSeleccionado.video_url });

    let thumbsHTML = '';
    listaMedia.forEach((item) => {
        const itemUrl = obtenerRutaImagenProducto(item.url);
        if (item.tipo === 'img') {
            thumbsHTML += `
                <button onclick="cambiarMediaModal('${itemUrl}', false)" type="button" class="w-full h-16 md:h-20 rounded-xl overflow-hidden border border-neutral-700 hover:border-orange-500 focus:border-orange-500 transition shrink-0 cursor-pointer bg-neutral-950 p-1 flex items-center justify-center">
                    <img src="${itemUrl}" onerror="this.onerror=null; this.src='${fallbackSvg}'" class="w-full h-full object-contain rounded-lg" alt="${productoSeleccionado.nombre}">
                </button>
            `;
        } else if (item.tipo === 'video') {
            thumbsHTML += `
                <button onclick="cambiarMediaModal('${itemUrl}', true)" type="button" class="w-full h-16 md:h-20 rounded-xl overflow-hidden border border-neutral-700 hover:border-orange-500 focus:border-orange-500 transition shrink-0 bg-neutral-950 flex items-center justify-center text-orange-400 cursor-pointer relative">
                    <i class="fa-solid fa-play text-sm md:text-base"></i>
                    <span class="absolute bottom-0 inset-x-0 text-[9px] md:text-[10px] bg-black/85 text-white text-center font-bold py-0.5">VIDEO</span>
                </button>
            `;
        }
    });

    let cartillaHTML = '';
    if (productoSeleccionado.cartilla_url) {
        const cartillaUrl = obtenerRutaImagenProducto(productoSeleccionado.cartilla_url);
        cartillaHTML = `
            <a href="${cartillaUrl}" target="_blank" class="inline-flex items-center gap-2 text-xs font-bold text-orange-400 hover:text-orange-300 bg-orange-600/15 px-3 py-1.5 rounded-lg border border-orange-500/30 transition cursor-pointer">
                <i class="fa-solid fa-ruler-horizontal text-xs"></i>
                <span>Guía / Medidas</span>
            </a>
        `;
    }

    const imagenInicialVisor = listaMedia.length > 0 ? obtenerRutaImagenProducto(listaMedia[0].url) : fallbackSvg;

    const contenido = `
        <div class="grid grid-cols-1 md:grid-cols-12 gap-4 sm:gap-6 items-start">
            <!-- Columna izquierda (miniaturas + imagen principal en fila en móvil; miniaturas + imagen en escritorio) -->
            <div class="md:col-span-7 modal-media-row">
                <div class="modal-thumbs-col no-scrollbar">
                    ${thumbsHTML}
                </div>
                <div class="modal-main-stage" id="modal-visor-principal">
                    <img id="modal-imagen-producto" src="${imagenInicialVisor}" onerror="this.onerror=null; this.src='${fallbackSvg}'" class="max-w-full max-h-full w-auto h-auto object-contain transition-all duration-300" alt="${productoSeleccionado.nombre}">
                </div>
            </div>

            <!-- Panel derecho de selección y compra -->
            <div class="md:col-span-5 space-y-3">
                <div class="space-y-1 pr-6">
                    <span class="text-[11px] font-bold text-sky-400 tracking-wider uppercase bg-sky-500/10 border border-sky-500/30 px-2 py-0.5 rounded-md inline-block">${productoSeleccionado.categoria}</span>
                    <h3 class="text-sm sm:text-base font-extrabold text-white leading-snug">${productoSeleccionado.nombre}</h3>

                    <div class="pt-1 space-y-1">
                        <span id="etiqueta-descuento" class="inline-block bg-orange-600 text-white text-[11px] font-black px-2.5 py-0.5 rounded-full uppercase tracking-wider" style="display: none;"></span>
                        <div class="flex items-center gap-2.5">
                            <span id="precio-tachado" class="text-xs sm:text-sm text-neutral-500 line-through font-bold" style="display: none;"></span>
                            <p id="modal-precio" class="text-xl sm:text-2xl font-black text-orange-400">$0.00</p>
                        </div>
                    </div>
                </div>
                ${cartillaHTML}
                <div class="space-y-2.5 border-t border-neutral-800 pt-2.5">
                    <div>
                        <label class="text-xs font-bold text-neutral-200 block mb-1">Talla / Opción:</label>
                        <div class="flex gap-1.5 flex-wrap" id="selector-tallas">
                            ${tallas.map((t, idx) => `<button onclick="seleccionarTalla('${t}')" id="btn-talla-${t}" type="button" class="btn-talla px-3 py-1 text-xs rounded-lg font-bold border ${idx === 0 ? 'bg-orange-600 text-white border-orange-600' : 'bg-neutral-950 text-neutral-300 border-neutral-700'} transition cursor-pointer">${t}</button>`).join('')}
                        </div>
                    </div>
                    <div>
                        <label class="text-xs font-bold text-neutral-200 block mb-1">Color / Variación:</label>
                        <div class="flex gap-1.5 flex-wrap" id="selector-colores"></div>
                    </div>
                    <div class="bg-neutral-950 border border-neutral-800 p-3 rounded-xl space-y-1.5 text-xs">
                        <div class="flex justify-between">
                            <span class="text-neutral-400">Variante:</span>
                            <span class="font-bold text-white"><span id="resumen-talla">${tallaSeleccionada}</span> / <span id="resumen-color">${colorSeleccionado}</span></span>
                        </div>
                        <div class="flex justify-between items-center">
                            <span class="text-neutral-400">Disponibilidad:</span>
                            <span class="font-mono text-[11px] font-bold text-emerald-400 bg-emerald-950 border border-emerald-800 px-2 py-0.5 rounded" id="modal-stock">Consultando...</span>
                        </div>
                        <div class="flex justify-between items-center pt-1">
                            <span class="text-neutral-200 font-bold">Cantidad:</span>
                            <div class="flex items-center border border-neutral-700 rounded-lg bg-neutral-900 overflow-hidden">
                                <button onclick="cambiarCantidadModal(-1)" type="button" class="px-2.5 py-1 bg-neutral-800 hover:bg-neutral-700 text-white font-extrabold transition cursor-pointer">-</button>
                                <input id="modal-cantidad-input" type="number" value="1" min="1" class="w-8 text-center text-xs font-black border-none outline-none bg-transparent text-white" readonly>
                                <button onclick="cambiarCantidadModal(1)" type="button" class="px-2.5 py-1 bg-neutral-800 hover:bg-neutral-700 text-white font-extrabold transition cursor-pointer">+</button>
                            </div>
                        </div>
                        <div class="flex justify-between items-center pt-1.5 text-sm font-black text-white border-t border-neutral-800">
                            <span>Total:</span>
                            <span id="modal-total-seleccion" class="text-orange-400 text-lg">$0.00</span>
                        </div>
                    </div>
                </div>
                <div class="grid grid-cols-2 gap-2 pt-1">
                    <button onclick="agregarAlCarrito(false)" type="button" class="bg-neutral-800 hover:bg-neutral-700 text-neutral-200 font-bold text-xs py-2.5 rounded-xl flex items-center justify-center gap-1.5 transition cursor-pointer"><span>Seguir Comprando</span></button>
                    <button onclick="agregarAlCarrito(true)" type="button" class="bg-orange-600 hover:bg-orange-500 text-white font-bold text-xs py-2.5 rounded-xl flex items-center justify-center gap-1.5 shadow-md shadow-orange-600/20 transition cursor-pointer"><span>Ir al Carrito</span></button>
                </div>
            </div>
        </div>
    `;

    document.getElementById("modal-contenido").innerHTML = contenido;
    document.getElementById("modal-producto").classList.remove("hidden");

    actualizarColoresDisponibles();
}

function cambiarMediaModal(url, esVideo) {
    const visor = document.getElementById('modal-visor-principal');
    if (!visor) return;
    const fallbackSvg = construirSvgFallback();

    if (esVideo) {
        visor.innerHTML = `
            <video controls autoplay class="max-w-full max-h-full w-auto h-auto object-contain bg-black rounded-xl">
                <source src="${url}" type="video/mp4">
            </video>
        `;
    } else {
        visor.innerHTML = `
            <img id="modal-imagen-producto" src="${url}" onerror="this.onerror=null; this.src='${fallbackSvg}'" class="max-w-full max-h-full w-auto h-auto object-contain transition-all duration-300" alt="${productoSeleccionado?.nombre || 'Producto'}">
        `;
    }
}

function cambiarCantidadModal(delta) {
    const variante = obtenerVarianteActual();
    const stockMax = variante ? variante.stock : 99;
    cantidadSeleccionada += delta;
    if (cantidadSeleccionada < 1) cantidadSeleccionada = 1;
    if (cantidadSeleccionada > stockMax && stockMax > 0) cantidadSeleccionada = stockMax;
    const inputElem = document.getElementById("modal-cantidad-input");
    if (inputElem) inputElem.value = cantidadSeleccionada;
    actualizarDetalleVariante();
}

function obtenerVarianteActual() {
    if (!productoSeleccionado || !productoSeleccionado.variantes) return null;
    const tSel = String(tallaSeleccionada).trim().toUpperCase();
    const cSel = String(colorSeleccionado).trim().toUpperCase();

    return productoSeleccionado.variantes.find(v => String(v.talla).trim().toUpperCase() === tSel && String(v.color).trim().toUpperCase() === cSel)
        || productoSeleccionado.variantes.find(v => String(v.talla).trim().toUpperCase() === tSel)
        || productoSeleccionado.variantes[0];
}

function actualizarColoresDisponibles() {
    if (!productoSeleccionado || !productoSeleccionado.variantes) return;

    const variantesDeTalla = productoSeleccionado.variantes.filter(v => v.talla === tallaSeleccionada);
    const coloresDisponibles = [...new Set(variantesDeTalla.map(v => v.color))];

    if (!coloresDisponibles.includes(colorSeleccionado)) {
        colorSeleccionado = coloresDisponibles[0] || "";
    }

    const contenedorColores = document.getElementById("selector-colores");
    if (!contenedorColores) return;

    contenedorColores.innerHTML = coloresDisponibles.map((c, idx) => {
        let bgHex = "#262626";
        const cLower = c.toLowerCase();
        if (cLower.includes('beige') || cLower.includes('nude') || cLower.includes('arena') || cLower.includes('cocoa')) bgHex = "#d4b293";
        else if (cLower.includes('blanco')) bgHex = "#ffffff";
        else if (cLower.includes('azul')) bgHex = "#38bdf8";
        else if (cLower.includes('vino') || cLower.includes('rojo') || cLower.includes('naranja')) bgHex = "#ea580c";
        else if (cLower.includes('gris')) bgHex = "#737373";
        else if (cLower.includes('negro')) bgHex = "#0a0a0c";

        const esSeleccionado = (c === colorSeleccionado || (idx === 0 && !colorSeleccionado));
        if (esSeleccionado && !colorSeleccionado) colorSeleccionado = c;

        const clasesBtn = esSeleccionado
            ? "bg-orange-600 text-white border-orange-500 shadow-xs"
            : "bg-neutral-950 text-neutral-300 border-neutral-700 hover:border-neutral-500";

        return `
            <button onclick="seleccionarColor('${c}')" id="btn-color-${c}" type="button" class="btn-color flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-xl font-bold border ${clasesBtn} transition cursor-pointer">
                <span class="w-3.5 h-3.5 rounded-full border border-neutral-500 inline-block shadow-2xs" style="background-color: ${bgHex};"></span>
                <span>${c}</span>
            </button>
        `;
    }).join('');

    actualizarDetalleVariante();
}

function seleccionarTalla(talla) {
    tallaSeleccionada = talla;
    document.querySelectorAll(".btn-talla").forEach(b => {
        b.classList.remove("bg-orange-600", "text-white", "border-orange-600");
        b.classList.add("bg-neutral-950", "text-neutral-300", "border-neutral-700");
    });
    const btn = document.getElementById(`btn-talla-${talla}`);
    if (btn) {
        btn.classList.remove("bg-neutral-950", "text-neutral-300", "border-neutral-700");
        btn.classList.add("bg-orange-600", "text-white", "border-orange-600");
    }

    actualizarColoresDisponibles();

    const variante = obtenerVarianteActual();
    const imgElem = document.getElementById("modal-imagen-producto");
    if (imgElem && productoSeleccionado) {
        const urlFoto = (variante && variante.imagen_url && variante.imagen_url.trim() !== "" && variante.imagen_url !== "null")
            ? variante.imagen_url
            : productoSeleccionado.imagen_url;
        imgElem.src = obtenerRutaImagenProducto(urlFoto);
    }
    actualizarDetalleVariante();
}

function seleccionarColor(color) {
    colorSeleccionado = color;
    document.querySelectorAll(".btn-color").forEach(b => {
        b.classList.remove("bg-orange-600", "text-white", "border-orange-500");
        b.classList.add("bg-neutral-950", "text-neutral-300", "border-neutral-700");
    });
    const btn = document.getElementById(`btn-color-${color}`);
    if (btn) {
        btn.classList.remove("bg-neutral-950", "text-neutral-300", "border-neutral-700");
        btn.classList.add("bg-orange-600", "text-white", "border-orange-500");
    }
    const variante = obtenerVarianteActual();
    const imgElem = document.getElementById("modal-imagen-producto");
    if (imgElem && productoSeleccionado) {
        const urlFoto = (variante && variante.imagen_url && variante.imagen_url.trim() !== "") ? variante.imagen_url : productoSeleccionado.imagen_url;
        imgElem.src = obtenerRutaImagenProducto(urlFoto);
    }
    actualizarDetalleVariante();
}

function actualizarDetalleVariante() {
    const variante = obtenerVarianteActual();
    if (variante && productoSeleccionado) {
        const precioOriginal = Number(variante.precio || 0);
        const precioFinal = Number(variante.precio_final !== undefined ? variante.precio_final : precioOriginal);
        const porcentajeDesc = Number(variante.descuento_porcentaje || 0);

        const etiquetaDesc = document.getElementById("etiqueta-descuento");
        const precioTachado = document.getElementById("precio-tachado");
        const modalPrecio = document.getElementById("modal-precio");

        if (porcentajeDesc > 0) {
            if (etiquetaDesc) {
                etiquetaDesc.innerText = `DESCUENTO ${porcentajeDesc}%`;
                etiquetaDesc.style.display = 'inline-block';
            }
            if (precioTachado) {
                precioTachado.innerText = `$${precioOriginal.toFixed(2)}`;
                precioTachado.style.display = 'inline';
            }
            if (modalPrecio) {
                modalPrecio.innerText = `$${precioFinal.toFixed(2)}`;
            }
        } else {
            if (etiquetaDesc) etiquetaDesc.style.display = 'none';
            if (precioTachado) precioTachado.style.display = 'none';
            if (modalPrecio) modalPrecio.innerText = `$${precioOriginal.toFixed(2)}`;
        }

        const totalLinea = precioFinal * cantidadSeleccionada;
        document.getElementById("resumen-talla").innerText = tallaSeleccionada;
        document.getElementById("resumen-color").innerText = colorSeleccionado;
        document.getElementById("modal-stock").innerText = `Stock: ${variante.stock} disp.`;
        document.getElementById("modal-total-seleccion").innerText = `$${totalLinea.toFixed(2)}`;
    }
}

function cerrarModal() {
    const modal = document.getElementById("modal-producto");
    if (modal) modal.classList.add("hidden");
}

function agregarAlCarrito(abrirDrawer = false) {
    const variante = obtenerVarianteActual();
    const cantAgregar = cantidadSeleccionada > 0 ? cantidadSeleccionada : 1;
    const precioBaseUnitario = Number(variante.precio || 0);
    const precioPromoUnitario = Number(variante.precio_final !== undefined ? variante.precio_final : precioBaseUnitario);
    const porcentajePromo = Number(variante.descuento_porcentaje || productoSeleccionado.descuento_oferta || 0);

    const itemExistente = carrito.find(item => item.sku === variante.sku);
    if (itemExistente) {
        itemExistente.cantidad += cantAgregar;
    } else {
        carrito.push({
            nombre: productoSeleccionado.nombre,
            sku: variante.sku,
            talla: tallaSeleccionada,
            color: colorSeleccionado,
            precio: precioPromoUnitario,
            precio_base: precioBaseUnitario,
            precio_promo: precioPromoUnitario,
            descuento_promo_pct: porcentajePromo,
            imagen_url: productoSeleccionado.imagen_url || construirSvgFallback(),
            categoria: productoSeleccionado.categoria,
            cantidad: cantAgregar
        });
    }
    cerrarModal();
    actualizarCarritoUI();
    sincronizarDescuentoClienteLogueado();
    if (abrirDrawer) toggleCarrito();
}

function obtenerPrecioEfectivoItem(item) {
    const base = Number(item.precio_base ?? item.precio ?? 0);
    const promo = Number(item.precio_promo ?? item.precio ?? base);
    const usuario = obtenerUsuarioLogueado();
    const pctMayor = usuario ? Number(usuario.descuento_porcentaje || 0) : 0;

    if (pctMayor <= 0 || base <= 0) {
        return promo;
    }

    const precioConMayor = Number((base * (1 - pctMayor / 100)).toFixed(2));
    return Math.min(promo, precioConMayor);
}

function calcularTotalCarrito() {
    if (!carrito || carrito.length === 0) return 0;
    if (cotizacionActivaCliente && typeof cotizacionActivaCliente.total_final === "number") {
        return cotizacionActivaCliente.total_final;
    }
    return carrito.reduce((sum, item) => sum + (obtenerPrecioEfectivoItem(item) * item.cantidad), 0);
}

function calcularAhorroMayoristaSobrePromo() {
    if (!carrito || carrito.length === 0) return 0;
    if (cotizacionActivaCliente && typeof cotizacionActivaCliente.ahorro_mayorista === "number") {
        return cotizacionActivaCliente.ahorro_mayorista;
    }
    return carrito.reduce((acc, item) => {
        const promo = Number(item.precio_promo ?? item.precio ?? 0);
        const efectivo = obtenerPrecioEfectivoItem(item);
        const diff = Math.max(0, promo - efectivo);
        return acc + (diff * item.cantidad);
    }, 0);
}

async function sincronizarDescuentoClienteLogueado() {
    const usuario = obtenerUsuarioLogueado();
    if (!usuario || !usuario.id || !carrito.length) {
        cotizacionActivaCliente = null;
        actualizarCarritoUI();
        return;
    }

    try {
        const res = await fetch('/api/web/auth/calcular-carrito', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                cliente_id: usuario.id,
                regla_descuento: "MAX_NO_ACUMULABLE",
                items: carrito.map(i => ({
                    sku: i.sku,
                    cantidad: i.cantidad,
                    precio_base: Number(i.precio_base ?? i.precio ?? 0),
                    precio_promo: Number(i.precio_promo ?? i.precio ?? 0),
                    descuento_promo_pct: Number(i.descuento_promo_pct || 0)
                }))
            })
        });
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === 'success') {
            cotizacionActivaCliente = data;
            actualizarCarritoUI();
        }
    } catch (e) {
        console.warn("No se pudo sincronizar descuento mayorista:", e);
    }
}

function togglePlanAcumulativo(activar) {
    esPlanAcumulativoActivo = activar;
    const contenedor = document.getElementById('contenedor-plan-acumulativo');

    if (activar && contenedor) {
        contenedor.classList.remove('hidden');
        const totalCarrito = calcularTotalCarrito();
        const abonoSugerido = (totalCarrito * 0.5).toFixed(2);
        const inputAbono = document.getElementById('input-abono-inicial');
        if (inputAbono) inputAbono.value = abonoSugerido;
        calcularSaldoPendiente();
    } else if (contenedor) {
        contenedor.classList.add('hidden');
    }
}

function calcularSaldoPendiente() {
    const totalCarrito = calcularTotalCarrito();
    const abonoInput = parseFloat(document.getElementById('input-abono-inicial')?.value) || 0;
    let saldo = totalCarrito - abonoInput;
    if (saldo < 0) saldo = 0;
    const textoSaldo = document.getElementById('texto-saldo-pendiente');
    if (textoSaldo) {
        textoSaldo.innerText = `$${saldo.toFixed(2)}`;
    }
}

function getVal(ids, defaultVal = "") {
    for (let id of ids) {
        const el = document.getElementById(id);
        if (el && el.value !== undefined && el.value !== null && el.value.trim() !== "") {
            return el.value.trim();
        }
    }
    return defaultVal;
}

function validarLopdpAceptado() {
    const checkLopdp = document.getElementById('check_lopdp');
    if (checkLopdp && !checkLopdp.checked) {
        alert("⚠️ Debes leer y aceptar los Términos y la Ley de Protección de Datos (LOPDP) para continuar con tu compra.");
        checkLopdp.focus();
        return false;
    }
    return true;
}

function limpiarEstadoYFormularioPostCompra() {
    carrito = [];
    cotizacionActivaCliente = null;
    actualizarCarritoUI();

    const drawer = document.getElementById("drawer-carrito");
    if (drawer) drawer.classList.add('hidden');

    const modalCheckout = document.getElementById('modalWhatsAppCheckout');
    if (modalCheckout) {
        modalCheckout.style.display = 'none';
        modalCheckout.classList.add('hidden');
    }

    document.querySelectorAll('.fixed, .absolute').forEach(el => {
        if (el.style.background && el.style.background.includes('rgba')) {
            el.remove();
        }
    });

    const formCheckout = document.getElementById('formCheckoutWapp');
    if (formCheckout) formCheckout.reset();

    irAInicio();

    const bannerExito = document.createElement('div');
    bannerExito.className = "fixed inset-x-4 top-10 mx-auto max-w-md bg-emerald-600 text-white px-6 py-5 rounded-2xl shadow-2xl z-[99999] text-center transition-all border-2 border-white";
    bannerExito.innerHTML = `
        <h3 class="font-black text-lg">🎉 ¡Pedido Exitoso!</h3>
        <p class="text-xs mt-1 text-emerald-50 font-medium">Tu orden fue procesada correctamente. Gracias por tu compra.</p>
    `;
    document.body.appendChild(bannerExito);

    setTimeout(() => {
        bannerExito.style.opacity = '0';
        setTimeout(() => bannerExito.remove(), 300);
    }, 3500);
}

async function procesarPedidoWhatsApp(event) {
    if (event) event.preventDefault();
    if (!validarLopdpAceptado()) return;

    if (carrito.length === 0) {
        alert("Tu carrito está vacío.");
        return;
    }

    const nombreCliente = getVal(['wapp_nombre', 'nombre-cliente', 'nombre'], '').trim();
    const telefonoCliente = getVal(['wapp_telefono', 'telefono-cliente', 'telefono'], '').trim();
    const correoCliente = getVal(['wapp_correo', 'correo-cliente', 'correo'], '').trim();
    const rucCedula = getVal(['wapp_ruc', 'ruccedula-cliente', 'ruccedula'], '').trim();
    const razonSocial = getVal(['wapp_razon', 'razon-social-cliente', 'razons'], nombreCliente).trim();
    const provincia = getVal(['wapp_provincia', 'provincia-cliente', 'provincia'], '').trim();
    const ciudad = getVal(['wapp_ciudad', 'ciudad-cliente', 'ciudad'], '').trim();
    const direccion = getVal(['wapp_direccion', 'direccion-cliente', 'direccion'], '').trim();
    const referencia = getVal(['wapp_referencia', 'referencia-cliente', 'referencia'], '').trim();

    if (!nombreCliente || !telefonoCliente || !correoCliente || !rucCedula || !razonSocial || !provincia || !ciudad || !direccion) {
        alert("⚠️ Por favor completa todos los campos obligatorios del formulario.");
        return;
    }

    const inputComprobante = document.getElementById('wapp_comprobante') || document.getElementById('input-comprobante-pago');
    const archivoComprobante = inputComprobante && inputComprobante.files[0] ? inputComprobante.files[0] : null;

    if (!archivoComprobante) {
        alert("⚠️ Debes adjuntar tu comprobante de pago o transferencia.");
        return;
    }

    const ventanaWhatsApp = window.open('about:blank', '_blank');

    const formData = new FormData();
    formData.append("nombre", nombreCliente);
    formData.append("telefono", telefonoCliente);
    formData.append("correo", correoCliente);
    formData.append("ruc_cedula", rucCedula);
    formData.append("razon_social", razonSocial);
    formData.append("provincia", provincia);
    formData.append("ciudad", ciudad);
    formData.append("direccion", direccion);
    formData.append("referencia", referencia);
    formData.append("items", JSON.stringify(carrito));
    formData.append("comprobante", archivoComprobante);

    const checkLopdp = document.getElementById('check_lopdp');
    formData.append('accept_lopdp', checkLopdp ? checkLopdp.checked : false);

    if (typeof esPlanAcumulativoActivo !== 'undefined' && esPlanAcumulativoActivo) {
        const abonoInput = parseFloat(document.getElementById('input-abono-inicial')?.value) || 0;
        formData.append("metodo_pago", "Plan Acumulativo");
        formData.append("abono_inicial", abonoInput);
    } else {
        formData.append("metodo_pago", "Transferencia");
        formData.append("abono_inicial", 0.0);
    }

    try {
        const res = await fetch('/api/web/auth/checkout-whatsapp', {
            method: 'POST',
            body: formData
        });

        const data = await res.json();
        if (res.ok && data.status === 'success' && data.whatsapp_url) {
            if (ventanaWhatsApp) ventanaWhatsApp.location.href = data.whatsapp_url;
            else window.open(data.whatsapp_url, '_blank');
            limpiarEstadoYFormularioPostCompra();
        } else {
            if (ventanaWhatsApp) ventanaWhatsApp.close();
            alert("Error al procesar el pedido: " + (data.detail || "Intente nuevamente."));
        }
    } catch (e) {
        if (ventanaWhatsApp) ventanaWhatsApp.close();
        alert("Error de conexión al procesar el pedido.");
    }
}

async function procesarPedidoCorreo(event) {
    if (event) event.preventDefault();
    if (!validarLopdpAceptado()) return;

    if (!carrito || carrito.length === 0) {
        alert("⚠️ Tu carrito está vacío.");
        return;
    }

    const nombreCliente = getVal(['wapp_nombre', 'nombre-cliente', 'nombre'], '').trim();
    const telefonoCliente = getVal(['wapp_telefono', 'telefono-cliente', 'telefono'], '').trim();
    const correoCliente = getVal(['wapp_correo', 'correo-cliente', 'correo'], '').trim();
    const rucCedula = getVal(['wapp_ruc', 'ruccedula-cliente', 'ruccedula'], '').trim();
    const razonSocial = getVal(['wapp_razon', 'razon-social-cliente', 'razons'], nombreCliente).trim();
    const provincia = getVal(['wapp_provincia', 'provincia-cliente', 'provincia'], '').trim();
    const ciudad = getVal(['wapp_ciudad', 'ciudad-cliente', 'ciudad'], '').trim();
    const direccion = getVal(['wapp_direccion', 'direccion-cliente', 'direccion'], '').trim();
    const referencia = getVal(['wapp_referencia', 'referencia-cliente', 'referencia'], '').trim();

    if (!nombreCliente || !telefonoCliente || !correoCliente || !rucCedula || !razonSocial || !provincia || !ciudad || !direccion) {
        alert("⚠️ Por favor completa todos los campos obligatorios del formulario.");
        return;
    }

    const inputComprobante = document.getElementById('wapp_comprobante') || document.getElementById('input-comprobante-pago');
    const archivoComprobante = inputComprobante && inputComprobante.files[0] ? inputComprobante.files[0] : null;

    if (!archivoComprobante) {
        alert("⚠️ Es obligatorio adjuntar tu comprobante de pago.");
        return;
    }

    const formData = new FormData();
    formData.append("nombre", nombreCliente);
    formData.append("telefono", telefonoCliente);
    formData.append("correo", correoCliente);
    formData.append("ruc_cedula", rucCedula);
    formData.append("razon_social", razonSocial);
    formData.append("provincia", provincia);
    formData.append("ciudad", ciudad);
    formData.append("direccion", direccion);
    formData.append("referencia", referencia);
    formData.append("items", JSON.stringify(carrito));
    formData.append("comprobante", archivoComprobante);

    const checkLopdp = document.getElementById('check_lopdp');
    formData.append('accept_lopdp', checkLopdp ? checkLopdp.checked : false);

    if (typeof esPlanAcumulativoActivo !== 'undefined' && esPlanAcumulativoActivo) {
        const abonoInput = parseFloat(document.getElementById('input-abono-inicial')?.value) || 0;
        formData.append("metodo_pago", "Plan Acumulativo");
        formData.append("abono_inicial", abonoInput);
    } else {
        formData.append("metodo_pago", "Transferencia");
        formData.append("abono_inicial", 0.0);
    }

    try {
        const res = await fetch('/api/web/auth/checkout-correo', {
            method: 'POST',
            body: formData
        });

        const data = await res.json();
        if (res.ok && data.status === 'success') {
            limpiarEstadoYFormularioPostCompra();
        } else {
            const errorMsg = typeof data.detail === 'object' ? JSON.stringify(data.detail, null, 2) : data.detail;
            alert("❌ Error al procesar el pedido por correo:\n" + (errorMsg || "Intente nuevamente."));
        }
    } catch (e) {
        alert("❌ Error de conexión con el servidor.");
    }
}

async function procesarPagoPaymentez(event) {
    if (event) event.preventDefault();
    if (!validarLopdpAceptado()) return;

    if (!carrito || carrito.length === 0) {
        alert("⚠️ Tu carrito está vacío.");
        return;
    }

    const nombreCliente = getVal(['wapp_nombre', 'nombre-cliente', 'nombre'], '').trim();
    const telefonoCliente = getVal(['wapp_telefono', 'telefono-cliente', 'telefono'], '').trim();
    const correoCliente = getVal(['wapp_correo', 'correo-cliente', 'correo'], '').trim();
    const rucCedula = getVal(['wapp_ruc', 'ruccedula-cliente', 'ruccedula'], '').trim();
    const razonSocial = getVal(['wapp_razon', 'razon-social-cliente', 'razons'], nombreCliente).trim();
    const provincia = getVal(['wapp_provincia', 'provincia-cliente', 'provincia'], '').trim();
    const ciudad = getVal(['wapp_ciudad', 'ciudad-cliente', 'ciudad'], '').trim();
    const direccion = getVal(['wapp_direccion', 'direccion-cliente', 'direccion'], '').trim();
    const referencia = getVal(['wapp_referencia', 'referencia-cliente', 'referencia'], '').trim();

    if (!nombreCliente || !telefonoCliente || !correoCliente || !rucCedula || !razonSocial || !provincia || !ciudad || !direccion) {
        alert("⚠️ Por favor completa todos los campos obligatorios.");
        return;
    }

    const checkLopdp = document.getElementById('check_lopdp');

    try {
        const payload = {
            monto: calcularTotalCarrito(),
            cliente_nombre: nombreCliente,
            cliente_correo: correoCliente,
            cliente_telefono: telefonoCliente,
            cliente_ruc: rucCedula,
            cliente_razon_social: razonSocial,
            provincia: provincia,
            ciudad: ciudad,
            direccion: direccion,
            referencia: referencia,
            items: carrito,
            accept_lopdp: checkLopdp ? checkLopdp.checked : false
        };

        const res = await fetch('/api/web/auth/paymentez-session', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        const data = await res.json();

        if (res.ok && data.redirect_url) {
            window.location.href = data.redirect_url;
        } else if (res.ok && data.status === 'success' && data.checkout_url && data.checkout_url !== '#') {
            window.location.href = data.checkout_url;
        } else {
            alert(data.mensaje || "Iniciando pasarela segura de Paymentez...");
            if (data.mode === 'sandbox_simulado') {
                limpiarEstadoYFormularioPostCompra();
            }
        }
    } catch (e) {
        alert("❌ No se pudo conectar con la pasarela de pagos Paymentez.");
    }
}

function actualizarCarritoUI() {
    const fallbackSvg = construirSvgFallback();
    const count = carrito.reduce((acc, item) => acc + item.cantidad, 0);
    const totalFinal = calcularTotalCarrito();
    const ahorroMayor = calcularAhorroMayoristaSobrePromo();

    if (document.getElementById("cart-count")) document.getElementById("cart-count").innerText = count;
    if (document.getElementById("carrito-total")) document.getElementById("carrito-total").innerText = `$${totalFinal.toFixed(2)}`;

    let desgloseEl = document.getElementById("carrito-desglose-mayorista");
    const totalEl = document.getElementById("carrito-total");
    if (totalEl && totalEl.parentElement) {
        if (!desgloseEl) {
            desgloseEl = document.createElement("div");
            desgloseEl.id = "carrito-desglose-mayorista";
            desgloseEl.className = "text-xs space-y-1 text-neutral-400";
            totalEl.parentElement.parentElement.insertBefore(desgloseEl, totalEl.parentElement);
        }
        if (ahorroMayor > 0) {
            desgloseEl.innerHTML = `
                <div class="flex justify-between text-sky-400 font-semibold"><span>Mejora por descuento mayorista (mayor valor):</span><span>-$${ahorroMayor.toFixed(2)}</span></div>
            `;
            desgloseEl.classList.remove("hidden");
        } else {
            desgloseEl.innerHTML = "";
            desgloseEl.classList.add("hidden");
        }
    }

    if (esPlanAcumulativoActivo) calcularSaldoPendiente();

    const container = document.getElementById("carrito-items");
    if (!container) return;
    if (carrito.length === 0) {
        container.innerHTML = `<div class="text-center py-12 text-neutral-400 text-xs">Tu carrito está vacío.</div>`;
        return;
    }

    container.innerHTML = carrito.map((item, index) => {
        const precioEfectivo = obtenerPrecioEfectivoItem(item);
        const precioPromo = Number(item.precio_promo ?? item.precio ?? precioEfectivo);
        const precioHtml = precioEfectivo < precioPromo
            ? `<div class="flex items-center gap-1.5"><span class="text-xs text-neutral-500 line-through">$${precioPromo.toFixed(2)}</span><span class="text-xs font-black text-orange-400">$${precioEfectivo.toFixed(2)} x ${item.cantidad}</span></div>`
            : `<span class="text-xs font-black text-orange-400">$${precioEfectivo.toFixed(2)} x ${item.cantidad}</span>`;

        return `
            <div class="flex items-center justify-between p-3 bg-neutral-950 border border-neutral-800 rounded-xl">
                <div class="flex items-center gap-3">
                    <img src="${obtenerRutaImagenProducto(item.imagen_url)}" onerror="this.onerror=null; this.src='${fallbackSvg}'" class="w-12 h-12 object-contain rounded-lg bg-neutral-900 p-1 border border-neutral-800">
                    <div>
                        <h4 class="text-xs font-bold text-white line-clamp-1">${item.nombre}</h4>
                        <p class="text-xs text-neutral-400">Opción: <b class="text-neutral-200">${item.talla}</b> | Variación: <b class="text-neutral-200">${item.color}</b></p>
                        ${precioHtml}
                    </div>
                </div>
                <button onclick="eliminarDelCarrito(${index})" class="text-neutral-400 hover:text-orange-500 text-xs p-1 cursor-pointer"><i class="fa-solid fa-trash-can"></i></button>
            </div>
        `;
    }).join('');
}

function eliminarDelCarrito(index) {
    carrito.splice(index, 1);
    cotizacionActivaCliente = null;
    actualizarCarritoUI();
    sincronizarDescuentoClienteLogueado();
}

function toggleCarrito() {
    const drawer = document.getElementById("drawer-carrito");
    if (!drawer) return;
    if (drawer.classList.contains('hidden')) {
        drawer.classList.remove('hidden');
        actualizarCarritoUI();
        sincronizarDescuentoClienteLogueado();
    } else {
        drawer.classList.add('hidden');
    }
}

function obtenerUsuarioLogueado() {
    const userStr = localStorage.getItem('usuario_tienda');
    if (!userStr) return null;
    try {
        return JSON.parse(userStr);
    } catch (e) {
        return null;
    }
}

function guardarUsuarioLogueado(usuarioObj) {
    localStorage.setItem('usuario_tienda', JSON.stringify(usuarioObj));
}

function actualizarBotonCuentaNav() {
    const usuario = obtenerUsuarioLogueado();
    const nombreNav = document.getElementById('nombre-usuario-nav');
    if (!nombreNav) return;
    nombreNav.innerText = usuario && usuario.nombre ? usuario.nombre.split(' ')[0] : "Mi Cuenta";
}

function gestionarClicCuenta() {
    if (obtenerUsuarioLogueado()) abrirModalPerfil();
    else abrirModalAuth();
}

function abrirModalAuth() {
    const modal = document.getElementById('modal-auth');
    if (modal) modal.classList.remove('hidden');
}

function cerrarModalAuth() {
    const modal = document.getElementById('modal-auth');
    if (modal) modal.classList.add('hidden');
}

function cambiarTabAuth(tipo) {
    const btnLogin = document.getElementById('tab-login-btn');
    const btnReg = document.getElementById('tab-registro-btn');
    const boxLogin = document.getElementById('form-login-container');
    const boxReg = document.getElementById('form-registro-container');
    if (!btnLogin || !btnReg || !boxLogin || !boxReg) return;

    if (tipo === 'login') {
        btnLogin.className = "flex-1 pb-2 font-bold text-sm text-orange-500 border-b-2 border-orange-500 cursor-pointer";
        btnReg.className = "flex-1 pb-2 font-bold text-sm text-neutral-400 cursor-pointer";
        boxLogin.classList.remove('hidden');
        boxReg.classList.add('hidden');
    } else {
        btnReg.className = "flex-1 pb-2 font-bold text-sm text-orange-500 border-b-2 border-orange-500 cursor-pointer";
        btnLogin.className = "flex-1 pb-2 font-bold text-sm text-neutral-400 cursor-pointer";
        boxReg.classList.remove('hidden');
        boxLogin.classList.add('hidden');
    }
}

function toggleVisibilidadPassword(inputId, iconId) {
    const input = document.getElementById(inputId);
    const icon = document.getElementById(iconId);
    if (!input || !icon) return;
    if (input.type === "password") {
        input.type = "text";
        icon.classList.remove("fa-eye");
        icon.classList.add("fa-eye-slash");
    } else {
        input.type = "password";
        icon.classList.remove("fa-eye-slash");
        icon.classList.add("fa-eye");
    }
}

async function ejecutarLogin(event) {
    event.preventDefault();
    const correo = document.getElementById('login-correo').value.trim();
    const password = document.getElementById('login-password').value;
    try {
        const res = await fetch('/api/web/auth/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ correo, password })
        });
        const data = await res.json();
        if (res.ok && data.status === 'success') {
            guardarUsuarioLogueado(data.cliente);
            cerrarModalAuth();
            actualizarBotonCuentaNav();
            await sincronizarDescuentoClienteLogueado();
            alert(data.mensaje);
        } else {
            alert("Error: " + (data.detail || "Credenciales incorrectas"));
        }
    } catch (e) { alert("Error de conexión."); }
}

async function ejecutarRegistro(event) {
    event.preventDefault();
    const nombre = document.getElementById('reg-nombre').value.trim();
    const ruc_cedula = (document.getElementById('reg-ruc')?.value || '').trim();
    const ciudad = (document.getElementById('reg-ciudad')?.value || '').trim();
    const correo = document.getElementById('reg-correo').value.trim();
    const password = document.getElementById('reg-password').value;
    const passwordConfirm = document.getElementById('reg-password-confirm').value;
    const telefono = document.getElementById('reg-telefono').value.trim();
    const direccion = document.getElementById('reg-direccion').value.trim();

    if (password !== passwordConfirm) {
        alert("⚠️ Las contraseñas no coinciden.");
        return;
    }

    try {
        const res = await fetch('/api/web/auth/registro', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                nombre,
                ruc_cedula,
                ciudad,
                correo,
                password,
                telefono,
                direccion,
                tipo_precio: "REGULAR",
                descuento_porcentaje: 0
            })
        });
        const data = await res.json();

        if (res.ok && data.status === 'success') {
            const clienteRegular = {
                ...data.cliente,
                tipo_precio: data.cliente?.tipo_precio === "MAYORISTA" && data.cliente?.codigo_mayorista
                    ? "MAYORISTA"
                    : "REGULAR",
                descuento_porcentaje: data.cliente?.codigo_mayorista ? Number(data.cliente?.descuento_porcentaje || 0) : 0
            };
            guardarUsuarioLogueado(clienteRegular);
            cerrarModalAuth();
            actualizarBotonCuentaNav();
            await sincronizarDescuentoClienteLogueado();
            alert(`${data.mensaje}\n\nSi eres cliente frecuente o mayorista, solicita tu código de mayorista para validación previa.`);
        } else {
            let msgError = "No se pudo completar el registro.";
            if (Array.isArray(data.detail)) {
                msgError = data.detail
                    .map(err => `${err.loc ? err.loc.slice(-1)[0] + ": " : ""}${err.msg}`)
                    .join("\n");
            } else if (typeof data.detail === "string") {
                msgError = data.detail;
            } else if (data.detail) {
                msgError = JSON.stringify(data.detail);
            }
            alert("Error:\n" + msgError);
        }
    } catch (e) {
        alert("Error de conexión.");
    }
}

function mostrarMensajeMayorista(texto, esError = false) {
    const el = document.getElementById('mensaje-mayorista-perfil');
    if (!el) return;
    el.innerText = texto;
    el.className = `text-xs font-semibold ${esError ? 'text-orange-400' : 'text-emerald-400'}`;
    el.classList.remove('hidden');
}

async function solicitarCodigoMayorista(datosSolicitud = null) {
    const usuario = obtenerUsuarioLogueado();
    const payload = datosSolicitud || {
        cliente_id: usuario?.id || null,
        nombre: usuario?.nombre || "",
        correo: usuario?.correo || "",
        telefono: usuario?.telefono || "",
        ruc_cedula: usuario?.ruc_cedula || "",
        ciudad: usuario?.ciudad || ""
    };

    try {
        const res = await fetch('/api/web/auth/solicitar-mayorista', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (res.ok && data.status === 'success') {
            const msg = data.mensaje || "Solicitud enviada. Será revisada y validada antes de asignar su código de mayorista.";
            mostrarMensajeMayorista(msg, false);
            alert(msg);
            return true;
        }
        const errMsg = data.detail || "No se pudo enviar la solicitud.";
        mostrarMensajeMayorista(errMsg, true);
        alert("Error: " + errMsg);
        return false;
    } catch (e) {
        mostrarMensajeMayorista("Error de conexión al enviar la solicitud de mayorista.", true);
        alert("Error de conexión al enviar la solicitud de mayorista.");
        return false;
    }
}

async function activarCodigoMayorista(codigoMayorista = null) {
    const usuario = obtenerUsuarioLogueado();
    const inputCodigo = document.getElementById('input-codigo-mayorista');
    const valorInput = codigoMayorista !== null && codigoMayorista !== undefined
        ? codigoMayorista
        : (inputCodigo ? inputCodigo.value : "");
    const codigoLimpio = String(valorInput || "").trim().toUpperCase();

    if (!codigoLimpio) {
        mostrarMensajeMayorista("⚠️ Ingresa tu código de mayorista.", true);
        alert("⚠️ Ingresa tu código de mayorista.");
        return false;
    }

    try {
        const res = await fetch('/api/web/auth/activar-codigo-mayorista', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                cliente_id: usuario?.id || null,
                correo: usuario?.correo || null,
                codigo_mayorista: codigoLimpio
            })
        });
        const data = await res.json();
        if (res.ok && data.status === 'success' && data.cliente) {
            guardarUsuarioLogueado(data.cliente);
            actualizarBotonCuentaNav();
            renderizarResumenPerfil(data.cliente);
            await sincronizarDescuentoClienteLogueado();
            const okMsg = data.mensaje || "Código de mayorista activado correctamente.";
            mostrarMensajeMayorista(okMsg, false);
            alert(okMsg);
            return true;
        }
        const errMsg = data.detail || "Código inválido o pendiente de validación.";
        mostrarMensajeMayorista(errMsg, true);
        alert("Error: " + errMsg);
        return false;
    } catch (e) {
        mostrarMensajeMayorista("Error de conexión al validar el código de mayorista.", true);
        alert("Error de conexión al validar el código de mayorista.");
        return false;
    }
}

function renderizarResumenPerfil(usuario) {
    if (!usuario) return;
    const nombreEl = document.getElementById('perfil-nombre');
    const perfilCorreoEl = document.getElementById('perfil-correo');
    const estadoMayEl = document.getElementById('perfil-estado-mayorista');
    const inicialEl = document.getElementById('perfil-inicial');
    const inputCod = document.getElementById('input-codigo-mayorista');

    const descPct = Number(usuario.descuento_porcentaje || 0);
    const tipoPrecio = usuario.tipo_precio || "REGULAR";
    const estatusMay = usuario.estatus_mayorista || "PENDIENTE";
    const codMay = usuario.codigo_mayorista ? ` • Código: ${usuario.codigo_mayorista}` : "";

    if (nombreEl) nombreEl.innerText = usuario.nombre || "Usuario";
    if (perfilCorreoEl) {
        perfilCorreoEl.innerText = descPct > 0
            ? `${usuario.correo || ""} • ${tipoPrecio} (${descPct}% dto. mayorista)${codMay}`
            : `${usuario.correo || ""} • ${tipoPrecio} (${estatusMay})${codMay}`;
    }
    if (estadoMayEl) {
        estadoMayEl.innerText = descPct > 0
            ? `Tarifa Mayorista Activa (${descPct}% dto.)`
            : `Tarifa ${tipoPrecio} • Estado: ${estatusMay}`;
    }
    if (inicialEl && usuario.nombre) {
        inicialEl.innerText = usuario.nombre.charAt(0).toUpperCase();
    }
    if (inputCod && usuario.codigo_mayorista && !inputCod.value) {
        inputCod.value = usuario.codigo_mayorista;
    }
}

async function abrirModalPerfil() {
    const usuario = obtenerUsuarioLogueado();
    if (!usuario) return;

    renderizarResumenPerfil(usuario);
    const msgEl = document.getElementById('mensaje-mayorista-perfil');
    if (msgEl) msgEl.classList.add('hidden');
    document.getElementById('modal-perfil').classList.remove('hidden');

    const container = document.getElementById('historial-pedidos-container');
    container.innerHTML = `<div class="text-center py-8 text-neutral-400 text-xs">Cargando tus pedidos...</div>`;

    try {
        const params = new URLSearchParams();
        if (usuario.correo) params.set("verificacion", usuario.correo);
        const queryStr = params.toString() ? `?${params.toString()}` : "";
        const res = await fetch(`/api/web/auth/pedidos/${usuario.id}${queryStr}`);
        const pedidos = await res.json();
        if (!res.ok || !Array.isArray(pedidos) || pedidos.length === 0) {
            container.innerHTML = `<div class="text-center py-8 text-neutral-400 text-xs">Aún no tienes compras registradas.</div>`;
            return;
        }
        container.innerHTML = pedidos.map(p => `
            <div class="bg-neutral-950 border border-neutral-800 rounded-xl p-3 text-xs space-y-1">
                <div class="flex justify-between font-bold text-white"><span>Factura #${p.numero_factura}</span><span class="text-orange-400">$${Number(p.total || 0).toFixed(2)}</span></div>
                <div class="flex justify-between text-neutral-400 text-xs"><span>Fecha: ${p.fecha}</span><span class="font-bold text-emerald-400 bg-emerald-950 border border-emerald-800 px-2 py-0.5 rounded">${p.estado_despacho}</span></div>
                ${p.es_plan_acumulativo ? `<div class="text-xs text-amber-400 font-bold">Plan Acumulativo (${p.estado_acumulativo}) — Saldo pendiente: $${Number(p.saldo_pendiente || 0).toFixed(2)}</div>` : ''}
                <div class="pt-1 border-t border-neutral-800 text-xs flex justify-between text-neutral-300"><span>Courier: <b>${p.courier}</b></span><span>Guía: <b>${p.numero_guia}</b></span></div>
            </div>
        `).join('');
    } catch (e) { container.innerHTML = `<div class="text-center py-8 text-orange-400 text-xs">Error al cargar historial.</div>`; }
}

function cerrarModalPerfil() {
    const modal = document.getElementById('modal-perfil');
    if (modal) modal.classList.add('hidden');
}

function cerrarSesion() {
    localStorage.removeItem('usuario_tienda');
    cotizacionActivaCliente = null;
    cerrarModalPerfil();
    actualizarBotonCuentaNav();
    actualizarCarritoUI();
    alert("Has cerrado sesión.");
}

function engancharBusquedaClientePorRuc() {
    const inputRuc = document.getElementById('wapp_ruc') || document.getElementById('ruccedula') || document.getElementById('ruc');
    if (!inputRuc) return;

    inputRuc.addEventListener('blur', async function() {
        const rucCedula = this.value.trim();
        if (rucCedula.length < 6) return;

        try {
            const response = await fetch(`/api/web/cliente/buscar/${rucCedula}`);
            const data = await response.json();

            if (data.encontrado) {
                setCampoFormulario(['wapp_nombre', 'nombre', 'razon_social'], data.nombre);
                setCampoFormulario(['wapp_telefono', 'telefono'], data.telefono);
                setCampoFormulario(['wapp_correo', 'correo'], data.correo);
                setCampoFormulario(['wapp_provincia', 'provincia'], data.provincia);
                setCampoFormulario(['wapp_ciudad', 'ciudad'], data.ciudad);
                setCampoFormulario(['wapp_direccion', 'direccion'], data.direccion);
                setCampoFormulario(['wapp_referencia', 'referencia'], data.referencia);
            }
        } catch (error) {
            console.error("Error al consultar el cliente:", error);
        }
    });
}

function setCampoFormulario(selectors, valor) {
    for (const sel of selectors) {
        const elemento = document.getElementById(sel) || document.querySelector(`[name="${sel}"]`);
        if (elemento) {
            elemento.value = valor || '';
            break;
        }
    }
}