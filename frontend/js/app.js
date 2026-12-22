"use strict";

/* =====================================================================
   CURIO — front end
   Vanilla JavaScript. All text that comes from an API or an external
   source goes through escapeHTML() before it is placed in the page, and
   every external link or image passes an allow-list first.
   ===================================================================== */

const pageTitles = {
    home: "Home",
    discover: "Discover",
    explore: "Explore",
    saved: "Saved discoveries",
    history: "Discovery history",
    settings: "Settings",
};

const DEFAULT_TIMEZONE = "Africa/Lagos";
const PAGE_SIZE = 24;

const RESOURCE_HOSTS = [
    "en.wikipedia.org",
    "www.wikidata.org",
    "wikidata.org",
    "openlibrary.org",
    "www.openlibrary.org",
    "youtube.com",
    "www.youtube.com",
    "youtu.be",
];

const IMAGE_HOSTS = [
    "upload.wikimedia.org",
    "i.ytimg.com",
    "covers.openlibrary.org",
];

const TYPE_INFO = {
    read: { label: "Read", icon: "read" },
    watch: { label: "Watch", icon: "watch" },
    do: { label: "Do", icon: "do" },
};

let categories = [];
let categoriesLoaded = false;
let preferences = null;
let selectedCategory = "";
let returnView = null;
let currentView = "home";
let settingsBaseline = "";
let toastTimer = null;

const discoveryCache = new Map();

const lists = {
    saved: {
        gridId: "saved-grid", countId: "saved-count", moreId: "saved-more",
        items: [], total: 0, query: "", status: "", loaded: false, loading: false,
        params: { saved: "true" },
    },
    history: {
        gridId: "history-grid", countId: "history-count", moreId: "history-more",
        items: [], total: 0, query: "", status: "", loaded: false, loading: false,
        params: {},
    },
};


/* ---------------------------------------------------------------------
   Small helpers
   --------------------------------------------------------------------- */

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => {
        const entities = {
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;",
        };

        return entities[character];
    });
}


function icon(name, extraClass = "") {
    return `<svg class="icon ${extraClass}" aria-hidden="true"><use href="#i-${escapeHTML(name)}"/></svg>`;
}


function browserTimezone() {
    try {
        return Intl.DateTimeFormat().resolvedOptions().timeZone || DEFAULT_TIMEZONE;
    } catch (error) {
        return DEFAULT_TIMEZONE;
    }
}


function userTimezone() {
    return preferences?.timezone || browserTimezone();
}


function showToast(message) {
    const toast = document.getElementById("toast");

    if (!toast) return;

    toast.textContent = message;
    toast.classList.add("show");

    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 2600);
}


function errorText(data) {
    const detail = data?.detail;

    if (typeof detail === "string") return detail;

    if (Array.isArray(detail)) {
        return detail.map(item => item.msg).filter(Boolean).join(" ");
    }

    return "";
}


async function api(path, { method = "GET", body } = {}) {
    // Tells the server this visitor's timezone the first time they arrive.
    const init = {
        method,
        headers: {
            "Accept": "application/json",
            "X-Timezone": browserTimezone(),
        },
    };

    if (body !== undefined) {
        init.headers["Content-Type"] = "application/json";
        init.body = JSON.stringify(body);
    }

    let response;

    try {
        response = await fetch(path, init);
    } catch (error) {
        throw new Error("Curio can't be reached. Check that it is still running.");
    }

    let data = null;

    try {
        data = await response.json();
    } catch (error) {
        data = null;
    }

    if (!response.ok) {
        throw new Error(
            errorText(data) || `Something went wrong (${response.status}).`
        );
    }

    return data;
}


function remember(discovery) {
    if (discovery && discovery.id != null) {
        discoveryCache.set(discovery.id, discovery);
    }

    return discovery;
}


/* ---------------------------------------------------------------------
   Time of day: greeting, date and the hero landscape
   --------------------------------------------------------------------- */

function hourInTimezone(timezone) {
    try {
        return Number(
            new Intl.DateTimeFormat("en-GB", {
                hour: "numeric",
                hourCycle: "h23",
                timeZone: timezone,
            }).format(new Date())
        );
    } catch (error) {
        return new Date().getHours();
    }
}


function getDaypart(hour) {
    if (hour >= 5 && hour < 12) return "morning";
    if (hour >= 12 && hour < 17) return "afternoon";
    if (hour >= 17 && hour < 21) return "evening";
    return "night";
}


function displayCurrentDate() {
    const dateElement = document.getElementById("current-date");

    if (!dateElement) return;

    try {
        dateElement.textContent = new Intl.DateTimeFormat("en-GB", {
            weekday: "long",
            day: "numeric",
            month: "long",
            year: "numeric",
            timeZone: userTimezone(),
        }).format(new Date());
    } catch (error) {
        dateElement.textContent = new Date().toDateString();
    }
}


function heroSceneHTML(daypart) {
    const bodies = {
        morning: '<circle class="scene-sun" cx="470" cy="176" r="58"/>',
        afternoon: '<circle class="scene-sun" cx="680" cy="86" r="48"/>',
        evening: '<circle class="scene-sun" cx="740" cy="182" r="70"/>',
        night: `
            <circle class="scene-sun" cx="720" cy="96" r="34"/>
            <circle fill="var(--sky-mid)" cx="734" cy="88" r="30"/>
            <circle class="scene-star" cx="330" cy="70" r="2"/>
            <circle class="scene-star" cx="410" cy="140" r="1.6"/>
            <circle class="scene-star" cx="500" cy="52" r="2.2"/>
            <circle class="scene-star" cx="580" cy="118" r="1.6"/>
            <circle class="scene-star" cx="640" cy="48" r="2"/>
            <circle class="scene-star" cx="820" cy="150" r="1.8"/>
            <circle class="scene-star" cx="860" cy="66" r="2.2"/>
            <circle class="scene-star" cx="120" cy="90" r="1.8"/>
            <circle class="scene-star" cx="1060" cy="80" r="2"/>`,
    };

    const birds = daypart === "night" ? "" : `
        <path class="scene-bird" d="M640 176 q10 -11 20 0 q10 -11 20 0"/>
        <path class="scene-bird" d="M690 204 q8 -9 16 0 q8 -9 16 0"/>
        <path class="scene-bird" d="M610 214 q7 -8 14 0 q7 -8 14 0"/>`;

    return `
        <svg viewBox="0 0 1200 380" preserveAspectRatio="xMidYMax slice" focusable="false">
            <g class="scene-sun-group">${bodies[daypart]}</g>
            ${birds}
            <path class="scene-m1" d="M0 250 L120 170 L220 230 L360 130 L520 240 L660 160 L800 235 L940 150 L1080 225 L1200 175 V380 H0Z"/>
            <path class="scene-m2" d="M0 300 L140 220 L260 285 L420 200 L560 290 L720 215 L880 295 L1040 225 L1200 285 V380 H0Z"/>
            <path class="scene-m3" d="M0 340 L180 285 L320 335 L500 275 L700 340 L880 290 L1060 340 L1200 305 V380 H0Z"/>
        </svg>
    `;
}


function updateHero() {
    const hero = document.getElementById("hero");
    const scene = document.getElementById("hero-scene");
    const greeting = document.getElementById("greeting");

    if (!hero || !scene || !greeting) return;

    const daypart = getDaypart(hourInTimezone(userTimezone()));

    greeting.textContent = daypart === "morning"
        ? "Good morning."
        : daypart === "afternoon"
            ? "Good afternoon."
            : "Good evening.";

    if (hero.dataset.daypart !== daypart || !scene.firstChild) {
        hero.dataset.daypart = daypart;
        scene.innerHTML = heroSceneHTML(daypart);
    }

    displayCurrentDate();
}


/* ---------------------------------------------------------------------
   Category art: flat illustrated scenes, one per category
   --------------------------------------------------------------------- */

const categoryArt = {
    history: `
        <rect class="bg" width="200" height="240"/>
        <circle class="c" cx="148" cy="62" r="24"/>
        <path class="b" opacity=".35" d="M0 168 Q50 150 100 168 T200 160 V240 H0Z"/>
        <polygon class="a" points="20,190 92,92 164,190"/>
        <polygon class="b" points="92,92 164,190 92,190"/>
        <polygon class="a" points="112,190 156,134 200,190"/>
        <polygon class="b" points="156,134 200,190 156,190"/>
        <path class="b" d="M0 196 Q60 180 120 198 T200 192 V240 H0Z"/>`,

    science: `
        <rect class="bg" width="200" height="240"/>
        <circle class="c" cx="30" cy="44" r="1.6"/><circle class="c" cx="170" cy="30" r="1.4"/>
        <circle class="c" cx="150" cy="196" r="1.8"/><circle class="c" cx="40" cy="200" r="1.4"/>
        <circle class="c" cx="176" cy="86" r="1.2"/><circle class="c" cx="64" cy="22" r="1.2"/>
        <ellipse class="sc" cx="100" cy="124" rx="82" ry="18" stroke-width="6" opacity=".55" transform="rotate(-18 100 124)"/>
        <circle class="a" cx="100" cy="122" r="44"/>
        <path class="b" opacity=".45" d="M58 108 Q100 98 142 108 L140 118 Q100 108 60 118Z"/>
        <path class="b" opacity=".35" d="M56 132 Q100 124 144 132 L140 142 Q100 134 58 142Z"/>
        <path class="sc" stroke-width="6" d="M18 124 A82 18 0 0 0 182 124" transform="rotate(-18 100 124)"/>`,

    geography: `
        <rect class="bg" width="200" height="240"/>
        <circle class="c" cx="58" cy="62" r="22"/>
        <path class="b" opacity=".55" d="M0 150 L50 96 L88 134 L130 78 L200 150 V240 H0Z"/>
        <path class="a" d="M0 172 L40 128 L76 160 L120 112 L170 160 L200 140 V240 H0Z"/>
        <path class="b" d="M0 198 L56 162 L104 202 L150 172 L200 202 V240 H0Z"/>
        <rect class="c" opacity=".5" y="208" width="200" height="32"/>
        <path class="sb" stroke-width="2" d="M20 220 H80 M110 228 H170 M50 234 H120"/>`,

    culture: `
        <rect class="bg" width="200" height="240"/>
        <circle class="c" cx="40" cy="44" r="3"/><circle class="c" cx="70" cy="34" r="3"/>
        <circle class="c" cx="100" cy="30" r="3"/><circle class="c" cx="130" cy="34" r="3"/>
        <circle class="c" cx="160" cy="44" r="3"/>
        <path class="a" d="M30 240 V120 A70 70 0 0 1 170 120 V240Z"/>
        <path class="b" d="M52 240 V124 A48 48 0 0 1 148 124 V240Z"/>
        <path class="c" d="M76 240 V128 A24 24 0 0 1 124 128 V240Z"/>`,

    food: `
        <rect class="bg" width="200" height="240"/>
        <path class="sc" stroke-width="4" stroke-linecap="round" d="M78 96 Q68 82 80 70 Q90 58 80 46"/>
        <path class="sc" stroke-width="4" stroke-linecap="round" d="M104 92 Q94 78 106 66 Q116 54 106 42"/>
        <path class="sb" stroke-width="5" stroke-linecap="round" d="M150 36 L114 118 M168 44 L128 124"/>
        <ellipse class="c" cx="100" cy="130" rx="58" ry="26"/>
        <path class="a" d="M26 130 H174 A74 74 0 0 1 26 130Z"/>
        <rect class="b" x="22" y="125" width="156" height="10" rx="5"/>
        <circle class="c" cx="70" cy="164" r="4"/><circle class="c" cx="100" cy="180" r="4"/><circle class="c" cx="130" cy="164" r="4"/>`,

    literature: `
        <rect class="bg" width="200" height="240"/>
        <rect class="a" x="26" y="92" width="24" height="106"/>
        <rect class="b" x="52" y="72" width="20" height="126"/>
        <rect class="c" x="74" y="106" width="26" height="92"/>
        <rect class="a" x="102" y="82" width="22" height="116"/>
        <rect class="c" x="126" y="58" width="24" height="140"/>
        <rect class="b" x="152" y="98" width="22" height="100" transform="rotate(14 163 198)"/>
        <rect class="bg" x="30" y="112" width="16" height="4"/><rect class="bg" x="30" y="170" width="16" height="4"/>
        <rect class="bg" x="130" y="80" width="16" height="4"/><rect class="bg" x="130" y="168" width="16" height="4"/>
        <rect class="b" x="14" y="198" width="172" height="12" rx="3"/>`,

    sports: `
        <rect class="bg" width="200" height="240"/>
        <rect class="a" x="50" width="50" height="240"/><rect class="a" x="150" width="50" height="240"/>
        <circle class="sc" cx="100" cy="96" r="46" stroke-width="3"/>
        <path class="sc" stroke-width="3" d="M0 96 H200"/>
        <circle class="c" cx="100" cy="150" r="34"/>
        <polygon class="b" points="100,134 116,146 110,164 90,164 84,146"/>
        <path class="sb" stroke-width="3" d="M100 134 V118 M116 146 L130 140 M110 164 L120 178 M90 164 L80 178 M84 146 L70 140"/>`,

    technology: `
        <rect class="bg" width="200" height="240"/>
        <path class="sc" stroke-width="2" opacity=".6" d="M0 60 H60 L80 80 M200 60 H150 L130 80 M0 192 H50 L76 166 M200 192 H156 L124 160"/>
        <circle class="c" cx="60" cy="60" r="4"/><circle class="c" cx="150" cy="60" r="4"/>
        <circle class="c" cx="50" cy="192" r="4"/><circle class="c" cx="156" cy="192" r="4"/>
        <g class="a" transform="translate(100 124)">
            <rect x="-8" y="-54" width="16" height="22"/>
            <rect x="-8" y="-54" width="16" height="22" transform="rotate(45)"/>
            <rect x="-8" y="-54" width="16" height="22" transform="rotate(90)"/>
            <rect x="-8" y="-54" width="16" height="22" transform="rotate(135)"/>
            <rect x="-8" y="-54" width="16" height="22" transform="rotate(180)"/>
            <rect x="-8" y="-54" width="16" height="22" transform="rotate(225)"/>
            <rect x="-8" y="-54" width="16" height="22" transform="rotate(270)"/>
            <rect x="-8" y="-54" width="16" height="22" transform="rotate(315)"/>
            <circle r="42"/>
            <circle class="bg" r="18"/>
            <circle class="c" r="7"/>
        </g>`,

    psychology: `
        <rect class="bg" width="200" height="240"/>
        <circle class="a" cx="80" cy="104" r="50" opacity=".92"/>
        <circle class="b" cx="122" cy="114" r="46" opacity=".85"/>
        <circle class="c" cx="100" cy="152" r="38"/>
        <path class="sb" stroke-width="2.5" stroke-dasharray="1 7" stroke-linecap="round" d="M100 36 C156 36 176 92 144 124 C112 156 66 122 88 90 C100 72 124 82 116 100"/>`,

    arts: `
        <rect class="bg" width="200" height="240"/>
        <path class="a" d="M20 132 A60 60 0 0 1 140 132Z"/>
        <rect class="b" x="112" y="38" width="62" height="62" transform="rotate(14 143 69)"/>
        <path class="c" d="M28 222 V152 A70 70 0 0 1 98 222Z"/>
        <circle class="a" cx="150" cy="178" r="26"/>
        <polygon class="b" points="116,222 156,152 196,222" opacity=".0"/>
        <path class="sb" stroke-width="5" stroke-linecap="round" d="M24 56 H84 M24 72 H64"/>`,

    business: `
        <rect class="bg" width="200" height="240"/>
        <rect class="b" x="26" y="152" width="30" height="58"/>
        <rect class="a" x="66" y="122" width="30" height="88"/>
        <rect class="b" x="106" y="94" width="30" height="116"/>
        <rect class="a" x="146" y="64" width="30" height="146"/>
        <path class="sc" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" d="M24 130 L82 100 L120 114 L176 42 M150 42 H176 V68"/>
        <circle class="c" cx="56" cy="64" r="20"/>
        <circle class="sb" stroke-width="3" cx="56" cy="64" r="12"/>
        <rect class="c" opacity=".5" x="14" y="212" width="172" height="4"/>`,

    wildcard: `
        <rect class="bg" width="200" height="240"/>
        <circle class="c" cx="152" cy="56" r="22"/>
        <g transform="translate(-12 0)">
            <path class="sc" stroke-width="3" stroke-linecap="round" d="M70 98 V78 M70 78 Q60 68 52 72 M70 78 Q80 66 90 70"/>
            <path class="a" d="M20 152 C20 114 62 98 108 102 C150 106 176 128 180 152 Z"/>
            <path class="a" d="M176 142 C184 126 196 120 194 98 C182 106 174 108 164 102 Z"/>
            <circle class="bg" cx="52" cy="124" r="3.5"/>
        </g>
        <path class="b" d="M0 150 Q25 142 50 150 T100 150 T150 150 T200 150 V240 H0Z"/>
        <path class="a" opacity=".25" d="M0 180 Q25 172 50 180 T100 180 T150 180 T200 180 V240 H0Z"/>`,
};


function artHTML(slug, extraClass = "") {
    const key = categoryArt[slug] ? slug : "wildcard";

    return `
        <div class="art ${escapeHTML(extraClass)}" data-art="${escapeHTML(key)}" aria-hidden="true">
            <svg viewBox="0 0 200 240" preserveAspectRatio="xMidYMid slice" focusable="false">${categoryArt[key]}</svg>
        </div>
    `;
}


/* ---------------------------------------------------------------------
   Safe URLs and images
   --------------------------------------------------------------------- */

function getSafeResourceURL(rawURL) {
    if (!rawURL) return null;

    try {
        const url = new URL(rawURL);

        if (
            url.protocol !== "https:" ||
            !RESOURCE_HOSTS.includes(url.hostname.toLowerCase())
        ) {
            return null;
        }

        return url;

    } catch (error) {
        return null;
    }
}


function getSafeImageURL(rawURL) {
    if (!rawURL) return null;

    try {
        const url = new URL(rawURL);

        if (
            url.protocol !== "https:" ||
            !IMAGE_HOSTS.includes(url.hostname.toLowerCase())
        ) {
            return null;
        }

        return url.href;

    } catch (error) {
        return null;
    }
}


function mediaHTML(discovery) {
    const slug = discovery.category?.slug || "wildcard";
    const imageURL = getSafeImageURL(discovery.image_url);

    if (!imageURL) return artHTML(slug);

    return `
        <img
            src="${escapeHTML(imageURL)}"
            alt="${escapeHTML(discovery.title || "Discovery")}"
            loading="lazy"
            decoding="async"
            referrerpolicy="no-referrer"
            data-art-fallback="${escapeHTML(slug)}"
        >
    `;
}


// Images that fail to load are replaced by the category's illustration.
document.addEventListener("error", event => {
    const image = event.target;

    if (!(image instanceof HTMLImageElement) || !image.dataset.artFallback) {
        return;
    }

    const holder = document.createElement("template");
    holder.innerHTML = artHTML(image.dataset.artFallback).trim();
    image.replaceWith(holder.content.firstElementChild);
}, true);


/* ---------------------------------------------------------------------
   Navigation
   --------------------------------------------------------------------- */

function setActiveView(view, { focus = true } = {}) {
    if (!pageTitles[view]) return;

    currentView = view;
    document.body.dataset.view = view;

    document.querySelectorAll("[data-page]").forEach(page => {
        const isActive = page.dataset.page === view;

        page.classList.toggle("active", isActive);
        page.setAttribute("aria-hidden", String(!isActive));
    });

    document.querySelectorAll("[data-view]").forEach(button => {
        const isActive = button.dataset.view === view;

        button.classList.toggle("active", isActive);

        if (isActive) {
            button.setAttribute("aria-current", "page");
        } else {
            button.removeAttribute("aria-current");
        }
    });

    document.title = `${pageTitles[view]} | Curio`;

    if (view === "home") loadHome();
    if (view === "explore" && !categoriesLoaded) loadCategories();
    if (view === "saved") loadList("saved");
    if (view === "history") loadList("history");
    if (view === "settings") loadSettings();

    window.scrollTo({ top: 0, behavior: "auto" });

    if (focus) {
        const heading = document.querySelector(
            `[data-page="${view}"] [tabindex="-1"]`
        );

        if (heading) heading.focus({ preventScroll: true });
    }
}


/* ---------------------------------------------------------------------
   Discovery presentation helpers
   --------------------------------------------------------------------- */

function typeInfo(discovery) {
    return TYPE_INFO[discovery.content_type] || TYPE_INFO.read;
}


function isBook(discovery) {
    return (
        discovery.content_type === "read" &&
        discovery.resources?.[0]?.source_name === "Open Library"
    );
}


function durationLabel(discovery) {
    const minutes = Number(discovery.estimated_minutes);
    const hasMinutes = Number.isInteger(minutes) && minutes > 0;

    if (discovery.content_type === "watch") return "Video";
    if (discovery.content_type === "do") {
        return hasMinutes ? `${minutes} min activity` : "Activity";
    }
    if (isBook(discovery)) return "Book";

    return hasMinutes ? `${minutes} min overview` : "Overview";
}


function metaLine(discovery) {
    return [
        discovery.category?.name || "Discovery",
        typeInfo(discovery).label,
        durationLabel(discovery),
    ].map(escapeHTML).join(" · ");
}


function parseActivityDescription(description) {
    const sections = {
        materials: [],
        steps: [],
    };

    let currentSection = null;

    const lines = String(description || "").split(/\r?\n/);

    lines.forEach(line => {
        const value = line.trim();

        if (/^materials:$/i.test(value)) {
            currentSection = "materials";
            return;
        }

        if (/^instructions:$/i.test(value)) {
            currentSection = "steps";
            return;
        }

        if (!value) return;

        if (currentSection === "materials") {
            sections.materials.push(value.replace(/^-\s*/, ""));
        }

        if (currentSection === "steps") {
            sections.steps.push(value.replace(/^\d+\.\s*/, ""));
        }
    });

    return sections;
}


function parseBookMetadata(resource, introduction) {
    const introParts = String(introduction || "").split(/\n\s*\n/);

    const metadata = String(
        resource?.description || introParts[1] || ""
    );

    const parts = metadata
        .split(/\s*[·]\s*|\s*Â·\s*/)
        .map(item => item.trim())
        .filter(Boolean);

    return {
        classification: parts.find(item =>
            ["Classic", "Modern", "Unknown"].includes(item)
        ) || "Unknown",

        publication: parts.find(item =>
            item.startsWith("First published ")
        ) || "",

        author: parts.find(item =>
            item.startsWith("By ")
        ) || "",

        access: parts.find(item =>
            item.startsWith("Reading access:")
        ) || "Reading access: Catalogue only",

        summary: introParts[0]?.trim() || "",
    };
}


function getResourceLabel(resource) {
    const safeURL = getSafeResourceURL(resource?.url);

    if (!safeURL) return "Explore this discovery";

    const hostname = safeURL.hostname.toLowerCase();

    if (hostname === "en.wikipedia.org") return "Read the full Wikipedia article";

    if (hostname === "wikidata.org" || hostname === "www.wikidata.org") {
        return "Explore this Wikidata entry";
    }

    if (hostname === "openlibrary.org" || hostname === "www.openlibrary.org") {
        return "View on Open Library";
    }

    if (
        hostname === "youtube.com" ||
        hostname === "www.youtube.com" ||
        hostname === "youtu.be"
    ) {
        return "Open video on YouTube";
    }

    return "Explore this discovery";
}


function externalLink(url, label) {
    return `
        <a
            class="resource-link"
            href="${escapeHTML(url)}"
            target="_blank"
            rel="noopener noreferrer"
        >
            ${escapeHTML(label)} ${icon("external", "icon-sm")}
        </a>
    `;
}


function renderBookDiscovery(resource, introduction) {
    const book = parseBookMetadata(resource, introduction);
    const safeURL = getSafeResourceURL(resource?.url);

    const publication = escapeHTML(book.publication);
    const author = escapeHTML(book.author);

    const summary = book.summary
        ? escapeHTML(book.summary)
        : "Explore this book and discover more about it.";

    const bodyHTML = `
        <div class="book-information">

            <div class="book-badges">
                <span class="book-era-badge">${escapeHTML(book.classification)}</span>
                <span class="book-access-badge">${escapeHTML(book.access)}</span>
            </div>

            ${publication || author ? `
                <div class="book-metadata">
                    ${publication ? `<span>${publication}</span>` : ""}
                    ${author ? `<span>${author}</span>` : ""}
                </div>
            ` : ""}

            <p class="discovery-introduction">${summary}</p>

        </div>
    `;

    const resourceHTML = safeURL
        ? `
            <div class="discovery-resource">
                <span class="resource-label">Explore this book</span>
                ${externalLink(safeURL.href, "View book and reading options")}
                <p class="resource-attribution">Book information provided by Open Library.</p>
            </div>
        `
        : `
            <div class="discovery-resource">
                <span class="resource-label">Book information</span>
                <p class="resource-unavailable">A reading link is not available for this book.</p>
                <p class="resource-attribution">Book information provided by Open Library.</p>
            </div>
        `;

    return { bodyHTML, resourceHTML };
}


function renderVideoDiscovery(resource, introduction, title) {
    const safeURL = getSafeResourceURL(resource?.url);

    let videoId = null;

    if (safeURL) {
        if (
            safeURL.hostname === "youtube.com" ||
            safeURL.hostname === "www.youtube.com"
        ) {
            videoId = safeURL.searchParams.get("v");
        }

        if (safeURL.hostname === "youtu.be") {
            videoId = safeURL.pathname.substring(1);
        }
    }

    const bodyHTML = `
        <p class="discovery-introduction">${escapeHTML(introduction)}</p>
    `;

    if (!videoId || !/^[A-Za-z0-9_-]{6,20}$/.test(videoId)) {
        return {
            bodyHTML,
            resourceHTML: `
                <div class="discovery-resource">
                    <span class="resource-label">Video</span>
                    <p class="resource-unavailable">The video preview is unavailable.</p>
                </div>
            `,
        };
    }

    const mediaHTML = `
        <div class="video-frame">
            <iframe
                src="https://www.youtube-nocookie.com/embed/${escapeHTML(videoId)}"
                title="${escapeHTML(title)}"
                loading="lazy"
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                referrerpolicy="strict-origin-when-cross-origin"
                allowfullscreen
            ></iframe>
        </div>
    `;

    const resourceHTML = `
        <div class="discovery-resource">
            <span class="resource-label">Watch video</span>
            ${externalLink(safeURL.href, "Open video on YouTube")}
            <p class="resource-attribution">Video provided by YouTube.</p>
        </div>
    `;

    return { mediaHTML, bodyHTML, resourceHTML };
}


function renderActivityDiscovery(resource, introduction) {
    const activity = parseActivityDescription(resource?.description);

    const materialsHTML = activity.materials.length
        ? `
            <section class="activity-section">
                <h3>Materials</h3>
                <ul>
                    ${activity.materials.map(item => `<li>${escapeHTML(item)}</li>`).join("")}
                </ul>
            </section>
        `
        : "";

    const stepsHTML = activity.steps.length
        ? `
            <section class="activity-section">
                <h3>Instructions</h3>
                <ol>
                    ${activity.steps.map(step => `<li>${escapeHTML(step)}</li>`).join("")}
                </ol>
            </section>
        `
        : "";

    const fallbackHTML =
        !activity.materials.length && !activity.steps.length
            ? `<p class="resource-unavailable">Activity instructions are unavailable.</p>`
            : "";

    const bodyHTML = `
        <div class="activity-information">
            <p class="discovery-introduction">${escapeHTML(introduction)}</p>
            ${materialsHTML}
            ${stepsHTML}
            ${fallbackHTML}
        </div>
    `;

    const resourceHTML = `
        <div class="activity-source">
            <span class="resource-label">Activity by Curio</span>
            <p>A practical discovery selected from Curio's activity collection.</p>
        </div>
    `;

    return { bodyHTML, resourceHTML };
}


function renderReadingDiscovery(resource, introduction) {
    const safeURL = getSafeResourceURL(resource?.url);

    const bodyHTML = `
        <div class="discovery-body">
            <p class="discovery-introduction">${escapeHTML(introduction)}</p>
        </div>
    `;

    const resourceHTML = safeURL
        ? `
            <div class="discovery-resource">
                <span class="resource-label">Start exploring</span>
                ${externalLink(safeURL.href, getResourceLabel(resource))}
                <p class="resource-attribution">Source: ${escapeHTML(resource?.source_name || "Curio")}</p>
            </div>
        `
        : `
            <div class="discovery-resource">
                <span class="resource-label">Explore further</span>
                <p class="resource-unavailable">No external resource is currently available.</p>
            </div>
        `;

    return { bodyHTML, resourceHTML };
}


function actionsHTML(discovery) {
    const saved = Boolean(discovery.is_saved);
    const done = discovery.status === "completed";
    const skipped = discovery.status === "skipped";

    return `
        <div class="actions" role="group" aria-label="Your actions">
            <button class="act" type="button" data-act="save" data-id="${discovery.id}" aria-pressed="${saved}">
                ${icon("bookmark")} <span>${saved ? "Saved" : "Save"}</span>
            </button>
            <button class="act" type="button" data-act="completed" data-id="${discovery.id}" aria-pressed="${done}">
                ${icon("check")} <span>${done ? "Done" : "Mark as done"}</span>
            </button>
            <button class="act" type="button" data-act="skipped" data-id="${discovery.id}" aria-pressed="${skipped}">
                ${icon("skip")} <span>${skipped ? "Skipped" : "Skip"}</span>
            </button>
        </div>
    `;
}


function assistantHTML(discovery) {
    if (!preferences?.ai_available) return "";

    const why = discovery.why_interesting
        ? `<p class="assistant-text" data-ai-why>${escapeHTML(discovery.why_interesting)}</p>`
        : `<div data-ai-why><button class="btn btn-ghost btn-sm" type="button" data-ai-explain="${discovery.id}">Why is this interesting?</button></div>`;

    return `
        <section class="assistant" aria-label="Curio assistant" data-assistant="${discovery.id}">
            <div class="assistant-head">${icon("sparkle")} Ask Curio</div>
            ${why}
            <form class="assistant-form" data-ai-form="${discovery.id}">
                <input type="text" name="question" minlength="3" maxlength="500" required
                    aria-label="Ask a question about this discovery"
                    placeholder="Ask a question about this…">
                <button class="btn btn-ink btn-sm" type="submit">Ask</button>
            </form>
            <p class="assistant-error" data-ai-error hidden></p>
            <div class="assistant-answer" data-ai-answer hidden></div>
        </section>
    `;
}


function renderDiscovery(discovery, { backTo = null } = {}) {
    const container = document.getElementById("discovery-result");

    if (!container) return;

    remember(discovery);

    const resources = Array.isArray(discovery.resources)
        ? discovery.resources
        : [];

    const resource = resources[0] || null;
    const contentType = discovery.content_type || "read";
    const introduction = String(discovery.introduction || "");
    const info = typeInfo(discovery);
    const title = discovery.title || "Untitled discovery";

    let rendered;
    let variant = contentType;

    if (contentType === "read" && resource?.source_name === "Open Library") {
        rendered = renderBookDiscovery(resource, introduction);
        variant = "book";

    } else if (contentType === "watch" && resource?.resource_type === "watch") {
        rendered = renderVideoDiscovery(resource, introduction, title);

    } else if (contentType === "do" && resource?.resource_type === "activity") {
        rendered = renderActivityDiscovery(resource, introduction);

    } else {
        rendered = renderReadingDiscovery(resource, introduction);
    }

    const media = rendered.mediaHTML || mediaHTML(discovery);

    const backButton = backTo
        ? `<button class="text-link result-back" type="button" data-back="${escapeHTML(backTo)}">${icon("arrow-left", "icon-sm")} Back to ${escapeHTML(pageTitles[backTo].toLowerCase())}</button>`
        : "";

    container.innerHTML = `
        <article class="result result-${escapeHTML(variant)}" data-discovery-id="${discovery.id}">

            <div class="result-media">${media}</div>

            <div class="result-main">

                ${backButton}

                <div class="result-meta">
                    <span class="tag">${escapeHTML(discovery.category?.name || "Discovery")}</span>
                    <span class="tag tag-type">${icon(info.icon)} ${escapeHTML(info.label)}</span>
                    <span class="reading-time mono">${escapeHTML(durationLabel(discovery))}</span>
                </div>

                <h2 class="result-title">${escapeHTML(title)}</h2>

                ${rendered.bodyHTML}
                ${rendered.resourceHTML}
                ${actionsHTML(discovery)}
                ${assistantHTML(discovery)}

            </div>
        </article>
    `;

    container.setAttribute("aria-busy", "false");

    container.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
}


function openDiscovery(discovery) {
    const backTo = currentView !== "discover" ? currentView : returnView;

    returnView = backTo;

    setActiveView("discover", { focus: false });
    renderDiscovery(discovery, { backTo });
}


/* ---------------------------------------------------------------------
   Discover: choosing and generating
   --------------------------------------------------------------------- */

function renderEmptyResult() {
    const container = document.getElementById("discovery-result");

    if (!container || container.children.length) return;

    container.innerHTML = `
        <div class="empty-result">
            ${artHTML(selectedCategory || "wildcard")}
            <div>
                <h2>Your discovery will appear here.</h2>
                <p>Press Surprise me. It can be something to read, watch or try.</p>
            </div>
        </div>
    `;
}


function renderPicker() {
    const picker = document.getElementById("category-picker");

    if (!picker) return;

    const options = [{ slug: "", name: "Anything" }, ...categories];

    picker.innerHTML = options.map(category => `
        <button
            class="chip"
            type="button"
            data-pick-category="${escapeHTML(category.slug)}"
            aria-pressed="${category.slug === selectedCategory}"
        >${escapeHTML(category.name)}</button>
    `).join("");

    updatePickerHint();
}


function updatePickerHint() {
    const hint = document.getElementById("picker-hint");

    if (!hint) return;

    const category = categories.find(item => item.slug === selectedCategory);

    hint.textContent = category
        ? category.description || `Something from ${category.name}.`
        : "Anything, Curio's choice.";
}


function pickCategory(slug) {
    selectedCategory = slug;

    document.querySelectorAll("[data-pick-category]").forEach(chip => {
        chip.setAttribute(
            "aria-pressed",
            String(chip.dataset.pickCategory === slug)
        );
    });

    updatePickerHint();
}


async function generateDiscovery(categorySlug = null) {
    const button = document.getElementById("generate-discovery");
    const container = document.getElementById("discovery-result");

    if (!button || !container || button.disabled) return;

    button.disabled = true;
    button.textContent = "Finding something interesting…";

    container.setAttribute("aria-busy", "true");

    container.innerHTML = `
        <div class="discovery-loading">
            ${artHTML(categorySlug || "wildcard", "loading-art")}
            <div>
                <h3>Looking for something worth your time…</h3>
                <p>Curio is searching its sources. This can take a few seconds.</p>
            </div>
        </div>
    `;

    try {
        const query = categorySlug
            ? `?category_slug=${encodeURIComponent(categorySlug)}`
            : "";

        const data = await api(`/api/discoveries/random${query}`, {
            method: "POST",
        });

        returnView = null;
        renderDiscovery(data);
        refreshHomeData();

    } catch (error) {
        console.error("Discovery generation failed:", error);

        container.innerHTML = `
            <div class="discovery-error">
                <h3>We couldn't find a discovery right now.</h3>
                <p>${escapeHTML(error.message)}</p>
                <button class="btn btn-ghost btn-sm" id="retry-discovery" type="button">
                    ${icon("refresh", "icon-sm")} Try again
                </button>
            </div>
        `;

        container.setAttribute("aria-busy", "false");

    } finally {
        button.disabled = false;
        button.innerHTML = `Surprise me ${icon("arrow-up-right")}`;
    }
}


function handleCategoryDiscovery(categorySlug) {
    pickCategory(categorySlug);
    setActiveView("discover", { focus: false });
    generateDiscovery(categorySlug);
}


/* ---------------------------------------------------------------------
   Saving, finishing and skipping
   --------------------------------------------------------------------- */

async function updateDiscovery(id, changes) {
    const updated = remember(
        await api(`/api/discoveries/${id}`, { method: "PATCH", body: changes })
    );

    syncDiscoveryUI(updated);
    loadStats();

    return updated;
}


function syncDiscoveryUI(discovery) {
    const id = String(discovery.id);
    const saved = Boolean(discovery.is_saved);

    document.querySelectorAll(`[data-save-toggle="${id}"]`).forEach(button => {
        button.setAttribute("aria-pressed", String(saved));
        button.setAttribute("aria-label", saved ? "Remove from saved" : "Save for later");
    });

    document.querySelectorAll(`.act[data-id="${id}"]`).forEach(button => {
        const action = button.dataset.act;
        const label = button.querySelector("span");

        const active = action === "save"
            ? saved
            : discovery.status === action;

        button.setAttribute("aria-pressed", String(active));

        if (label) {
            label.textContent = {
                save: active ? "Saved" : "Save",
                completed: active ? "Done" : "Mark as done",
                skipped: active ? "Skipped" : "Skip",
            }[action];
        }
    });

    document.querySelectorAll(`.mcard[data-id="${id}"] .mstatus`).forEach(status => {
        status.outerHTML = statusHTML(discovery);
    });

    if (!saved && currentView === "saved") {
        removeCardFromList("saved", discovery.id);
    }
}


function removeCardFromList(key, id) {
    const list = lists[key];
    const card = document.querySelector(`#${list.gridId} .mcard[data-id="${id}"]`);

    list.items = list.items.filter(item => item.id !== id);
    list.total = Math.max(0, list.total - 1);

    if (card) card.remove();

    updateListChrome(key);

    if (!list.items.length) renderList(key, true);
}


async function toggleSave(id) {
    const current = discoveryCache.get(id);
    const next = !(current?.is_saved);

    try {
        await updateDiscovery(id, { is_saved: next });
        showToast(next ? "Saved for later." : "Removed from saved.");

    } catch (error) {
        showToast(error.message);
    }
}


async function toggleStatus(id, status) {
    const current = discoveryCache.get(id);
    const next = current?.status === status ? "new" : status;

    try {
        await updateDiscovery(id, { status: next });

        if (next === "completed") showToast("Marked as done.");
        if (next === "skipped") showToast("Skipped.");

    } catch (error) {
        showToast(error.message);
    }
}


/* ---------------------------------------------------------------------
   Home: daily discovery, journey and recent finds
   --------------------------------------------------------------------- */

function dailySkeletonHTML() {
    return `
        <div class="skeleton-card" aria-hidden="true">
            <div class="sk sk-media"></div>
            <div class="sk-body">
                <div class="sk sk-line" style="width:40%"></div>
                <div class="sk sk-title"></div>
                <div class="sk sk-line"></div>
                <div class="sk sk-line" style="width:70%"></div>
            </div>
        </div>
    `;
}


function dailyCardHTML(discovery) {
    return `
        <article class="daily-card">
            <div class="daily-media">
                ${mediaHTML(discovery)}
                <span class="flag">Daily discovery</span>
            </div>
            <div class="daily-body">
                <p class="meta-line mono">${metaLine(discovery)}</p>
                <h2 class="daily-title">${escapeHTML(discovery.title)}</h2>
                <p class="daily-intro">${escapeHTML(discovery.introduction)}</p>
                <button class="btn btn-ink btn-block" type="button" data-open-discovery="${discovery.id}">
                    Explore today's topic ${icon("arrow-up-right")}
                </button>
            </div>
        </article>
    `;
}


function dailyEmptyHTML(title, text, buttons) {
    return `
        <div class="daily-empty">
            <h2>${escapeHTML(title)}</h2>
            <p>${escapeHTML(text)}</p>
            <div class="actions">${buttons}</div>
        </div>
    `;
}


function renderDaily(data) {
    const slot = document.getElementById("daily-slot");

    if (!slot) return;

    if (data.status === "ready" && data.discovery) {
        remember(data.discovery);
        slot.innerHTML = dailyCardHTML(data.discovery);

    } else if (data.status === "scheduled") {
        slot.innerHTML = dailyEmptyHTML(
            `Today's discovery arrives at ${data.time}.`,
            "Want to see it sooner? Curio can prepare it now.",
            `<button class="btn btn-ink" type="button" data-daily-now>Open it now ${icon("arrow-up-right")}</button>`
        );

    } else if (data.status === "disabled") {
        slot.innerHTML = dailyEmptyHTML(
            "Daily discovery is switched off.",
            "Turn it on in Settings and Curio will prepare one each day.",
            `<button class="btn btn-ink" type="button" data-view="settings">Open settings</button>
             <button class="btn btn-ghost" type="button" data-surprise>Surprise me instead</button>`
        );

    } else {
        slot.innerHTML = dailyEmptyHTML(
            "Today's discovery isn't ready yet.",
            data.message || "Curio couldn't reach its sources.",
            `<button class="btn btn-ink" type="button" data-daily-retry>${icon("refresh", "icon-sm")} Try again</button>
             <button class="btn btn-ghost" type="button" data-surprise>Surprise me instead</button>`
        );
    }

    slot.setAttribute("aria-busy", "false");
}


async function loadDaily(force = false) {
    const slot = document.getElementById("daily-slot");

    if (!slot) return;

    slot.setAttribute("aria-busy", "true");

    if (force || !slot.firstElementChild) slot.innerHTML = dailySkeletonHTML();

    try {
        renderDaily(
            await api("/api/daily", { method: force === "now" ? "POST" : "GET" })
        );

    } catch (error) {
        renderDaily({ status: "unavailable", message: error.message });
    }
}


async function loadStats() {
    try {
        const stats = await api("/api/stats");

        document.getElementById("stat-discovered").textContent = stats.discovered;
        document.getElementById("stat-completed").textContent = stats.completed;
        document.getElementById("stat-saved").textContent = stats.saved;

    } catch (error) {
        console.error("Unable to load stats:", error);
    }
}


function recentCardHTML(discovery) {
    return `
        <li>
            <button class="rcard" type="button" data-open-discovery="${discovery.id}">
                <div class="rcard-media">${mediaHTML(discovery)}</div>
                <p class="rcard-title">${escapeHTML(discovery.title)}</p>
                <p class="rcard-meta mono">${escapeHTML(discovery.category?.name || "")} · ${escapeHTML(typeInfo(discovery).label)}</p>
            </button>
        </li>
    `;
}


async function loadRecent() {
    const section = document.getElementById("recent-section");
    const rail = document.getElementById("recent-rail");

    if (!section || !rail) return;

    try {
        const data = await api("/api/discoveries?limit=8");

        data.items.forEach(remember);

        rail.innerHTML = data.items.map(recentCardHTML).join("");
        section.hidden = data.items.length === 0;

    } catch (error) {
        console.error("Unable to load recent discoveries:", error);
    }
}


function refreshHomeData() {
    loadStats();
    loadRecent();
}


async function loadPreferences() {
    try {
        preferences = await api("/api/preferences");
    } catch (error) {
        console.error("Unable to load preferences:", error);
    }

    updateHero();

    return preferences;
}


async function loadHome() {
    updateHero();
    loadDaily();
    refreshHomeData();

    if (!categoriesLoaded) loadCategories();
}


/* ---------------------------------------------------------------------
   Explore
   --------------------------------------------------------------------- */

function renderCategories(items) {
    const categoryGrid = document.getElementById("categories-grid");
    const resultCount = document.getElementById("category-result-count");

    if (!categoryGrid || !resultCount) return;

    resultCount.textContent =
        `${items.length} ${items.length === 1 ? "category" : "categories"}`;

    if (items.length === 0) {
        categoryGrid.innerHTML = `
            <p class="empty-search">No categories match your search. Try another word.</p>
        `;

        return;
    }

    categoryGrid.innerHTML = items.map(category => {
        const slug = escapeHTML(category.slug);

        return `
            <article class="cat" data-category="${slug}">
                ${artHTML(category.slug, "cat-art")}

                <div class="cat-text">
                    <h3>${escapeHTML(category.name)}</h3>
                    <p>${escapeHTML(category.description)}</p>

                    <button
                        class="category-action"
                        data-discover-category="${slug}"
                        type="button"
                        aria-label="Discover something in ${escapeHTML(category.name)}"
                    >
                        Discover ${icon("arrow-up-right", "icon-sm")}
                    </button>
                </div>
            </article>
        `;
    }).join("");
}


function filterCategories() {
    const searchInput = document.getElementById("category-search");

    if (!searchInput) return;

    const searchTerm = searchInput.value.trim().toLowerCase();

    renderCategories(categories.filter(category => {
        const name = String(category.name || "").toLowerCase();
        const description = String(category.description || "").toLowerCase();

        return name.includes(searchTerm) || description.includes(searchTerm);
    }));
}


async function loadCategories(forceRefresh = false) {
    const categoryGrid = document.getElementById("categories-grid");
    const resultCount = document.getElementById("category-result-count");

    if (!categoryGrid || !resultCount) return;

    if (categoriesLoaded && !forceRefresh) {
        filterCategories();
        return;
    }

    categoryGrid.innerHTML = `<p class="loading-message">Loading categories…</p>`;
    resultCount.textContent = "";

    try {
        const data = await api("/api/categories");

        if (!Array.isArray(data)) throw new Error("Unexpected category response.");

        categories = data;
        categoriesLoaded = true;

        const categoryCount = document.getElementById("category-count");

        if (categoryCount) categoryCount.textContent = categories.length;

        renderPicker();
        filterCategories();

        if (currentView === "settings") renderSettingsInterests();

    } catch (error) {
        console.error("Unable to load categories:", error);

        categoriesLoaded = false;
        resultCount.textContent = "Unavailable";

        categoryGrid.innerHTML = `
            <div class="error-message">
                <p>We couldn't load the categories. ${escapeHTML(error.message)}</p>
                <button class="btn btn-ghost btn-sm" id="retry-categories" type="button">
                    ${icon("refresh", "icon-sm")} Try again
                </button>
            </div>
        `;
    }
}


/* ---------------------------------------------------------------------
   Saved and history
   --------------------------------------------------------------------- */

function statusHTML(discovery) {
    if (discovery.status === "completed") {
        return `<p class="mstatus" data-status="completed">${icon("check")} Completed</p>`;
    }

    if (discovery.status === "skipped") {
        return `<p class="mstatus" data-status="skipped">${icon("skip")} Skipped</p>`;
    }

    return `<p class="mstatus" data-status="new" hidden></p>`;
}


function masonryCardHTML(discovery) {
    const info = typeInfo(discovery);
    const saved = Boolean(discovery.is_saved);

    return `
        <article class="mcard" data-id="${discovery.id}" data-type="${escapeHTML(discovery.content_type)}">
            <button class="mcard-open" type="button" data-open-discovery="${discovery.id}">
                <div class="mmedia">
                    ${mediaHTML(discovery)}
                    <span class="mtype">${icon(info.icon)} ${escapeHTML(info.label)}</span>
                </div>
                <div class="mbody">
                    <p class="mcard-meta mono">${escapeHTML(discovery.category?.name || "")} · ${escapeHTML(durationLabel(discovery))}</p>
                    <h3 class="mcard-title">${escapeHTML(discovery.title)}</h3>
                    ${statusHTML(discovery)}
                </div>
            </button>
            <button
                class="msave"
                type="button"
                data-save-toggle="${discovery.id}"
                aria-pressed="${saved}"
                aria-label="${saved ? "Remove from saved" : "Save for later"}"
            >${icon("bookmark")}</button>
        </article>
    `;
}


function listEmptyHTML(key) {
    const list = lists[key];
    const filtered = Boolean(list.query || list.status);

    if (filtered) {
        return `
            <div class="empty-state">
                <div>
                    <h2>Nothing matches.</h2>
                    <p>Try a different word, or clear the filter.</p>
                </div>
                <button class="btn btn-ghost btn-sm" type="button" data-clear-filters="${key}">Clear filters</button>
            </div>
        `;
    }

    if (key === "saved") {
        return `
            <div class="empty-state">
                ${artHTML("literature")}
                <div>
                    <h2>Nothing saved yet.</h2>
                    <p>Tap the bookmark on any discovery and it will wait for you here.</p>
                </div>
                <button class="btn btn-ink" type="button" data-view="discover">Find something ${icon("arrow-up-right")}</button>
            </div>
        `;
    }

    return `
        <div class="empty-state">
            ${artHTML("wildcard")}
            <div>
                <h2>No discoveries yet.</h2>
                <p>Everything Curio shows you will be kept here.</p>
            </div>
            <button class="btn btn-ink" type="button" data-view="discover">Find something ${icon("arrow-up-right")}</button>
        </div>
    `;
}


function updateListChrome(key) {
    const list = lists[key];
    const count = document.getElementById(list.countId);
    const more = document.getElementById(list.moreId);

    if (count) {
        count.textContent = list.loaded
            ? `${list.total} ${list.total === 1 ? "discovery" : "discoveries"}`
            : "";
    }

    if (more) more.hidden = list.items.length >= list.total;
}


function renderList(key, replace) {
    const list = lists[key];
    const grid = document.getElementById(list.gridId);

    if (!grid) return;

    if (!list.items.length) {
        grid.innerHTML = listEmptyHTML(key);
    } else if (replace) {
        grid.innerHTML = list.items.map(masonryCardHTML).join("");
    }

    updateListChrome(key);
}


async function loadList(key, { reset = true } = {}) {
    const list = lists[key];
    const grid = document.getElementById(list.gridId);

    if (!grid || list.loading) return;

    list.loading = true;

    if (reset) {
        list.items = [];
        list.total = 0;
    }

    const params = new URLSearchParams({
        ...list.params,
        limit: String(PAGE_SIZE),
        offset: String(list.items.length),
    });

    if (list.query) params.set("q", list.query);
    if (list.status) params.set("status", list.status);

    try {
        const data = await api(`/api/discoveries?${params}`);

        data.items.forEach(remember);

        const fresh = data.items;

        list.items = reset ? fresh : [...list.items, ...fresh];
        list.total = data.total;
        list.loaded = true;

        if (reset || !fresh.length) {
            renderList(key, true);
        } else {
            grid.insertAdjacentHTML("beforeend", fresh.map(masonryCardHTML).join(""));
            updateListChrome(key);
        }

    } catch (error) {
        console.error(`Unable to load ${key}:`, error);

        grid.innerHTML = `
            <div class="error-message">
                <p>We couldn't load this list. ${escapeHTML(error.message)}</p>
                <button class="btn btn-ghost btn-sm" type="button" data-retry-list="${key}">
                    ${icon("refresh", "icon-sm")} Try again
                </button>
            </div>
        `;

    } finally {
        list.loading = false;
    }
}


function debounce(callback, delay = 250) {
    let timer;

    return (...args) => {
        clearTimeout(timer);
        timer = setTimeout(() => callback(...args), delay);
    };
}


/* ---------------------------------------------------------------------
   Settings
   --------------------------------------------------------------------- */

function readSettingsForm() {
    return {
        category_slugs: [...document.querySelectorAll("[data-interest][aria-pressed='true']")]
            .map(chip => chip.dataset.interest)
            .sort(),
        randomness_level:
            document.querySelector("input[name='randomness']:checked")?.value || "balanced",
        daily_discovery_enabled:
            document.getElementById("settings-daily-enabled")?.getAttribute("aria-checked") === "true",
        daily_discovery_time:
            document.getElementById("settings-daily-time")?.value || "",
        timezone:
            document.getElementById("settings-timezone")?.value.trim() || "",
    };
}


function renderSettingsInterests() {
    const holder = document.getElementById("settings-interests");

    if (!holder || !preferences) return;

    const selected = new Set(preferences.category_slugs);

    holder.innerHTML = categories
        .filter(category => category.slug !== "wildcard")
        .map(category => `
            <button class="chip" type="button" data-interest="${escapeHTML(category.slug)}"
                aria-pressed="${selected.has(category.slug)}">
                ${escapeHTML(category.name)}
            </button>
        `).join("");
}


function syncDailyFields() {
    const enabled =
        document.getElementById("settings-daily-enabled")?.getAttribute("aria-checked") === "true";

    ["settings-daily-time", "settings-timezone"].forEach(id => {
        const input = document.getElementById(id);

        if (!input) return;

        input.disabled = !enabled;
        input.closest(".field")?.classList.toggle("disabled", !enabled);
    });
}


function updateSettingsDirty() {
    const save = document.getElementById("settings-save");

    if (!save) return;

    save.disabled = JSON.stringify(readSettingsForm()) === settingsBaseline;
}


function populateTimezones() {
    const list = document.getElementById("timezone-list");

    if (!list || list.children.length) return;

    let zones = [];

    try {
        zones = Intl.supportedValuesOf("timeZone");
    } catch (error) {
        zones = [
            "Africa/Lagos", "Africa/Nairobi", "Africa/Johannesburg", "Europe/London",
            "Europe/Paris", "America/New_York", "America/Los_Angeles",
            "Asia/Dubai", "Asia/Kolkata", "Asia/Tokyo", "Australia/Sydney", "UTC",
        ];
    }

    list.innerHTML = zones.map(zone => `<option value="${escapeHTML(zone)}"></option>`).join("");
}


function renderSettings() {
    if (!preferences) return;

    renderSettingsInterests();
    populateTimezones();

    const radio = document.querySelector(
        `input[name='randomness'][value='${preferences.randomness_level}']`
    );

    if (radio) radio.checked = true;

    const toggle = document.getElementById("settings-daily-enabled");

    if (toggle) {
        toggle.setAttribute("aria-checked", String(preferences.daily_discovery_enabled));
    }

    document.getElementById("settings-daily-time").value = preferences.daily_discovery_time;

    const timezone = document.getElementById("settings-timezone");

    timezone.value = preferences.timezone;
    timezone.removeAttribute("aria-invalid");

    syncDailyFields();

    // Visitors never see server set-up details: the section only
    // appears when the assistant is actually available.
    const aiSection = document.getElementById("ai-fieldset");

    if (aiSection) aiSection.hidden = !preferences.ai_available;

    resetDeleteButton();

    settingsBaseline = JSON.stringify(readSettingsForm());
    updateSettingsDirty();
}


function resetDeleteButton() {
    const button = document.getElementById("delete-data");

    if (!button) return;

    button.dataset.confirm = "false";
    button.textContent = "Delete my data";
}


async function deleteMyData(button) {
    if (button.dataset.confirm !== "true") {
        button.dataset.confirm = "true";
        button.textContent = "Tap again to erase everything";
        return;
    }

    button.disabled = true;

    try {
        await api("/api/me", { method: "DELETE" });
        window.location.reload();

    } catch (error) {
        button.disabled = false;
        resetDeleteButton();
        showToast(error.message);
    }
}


async function loadSettings() {
    const status = document.getElementById("settings-status");

    if (status) {
        status.textContent = "";
        status.removeAttribute("data-state");
    }

    if (!categoriesLoaded) await loadCategories();

    await loadPreferences();

    renderSettings();
}


async function saveSettings(event) {
    event.preventDefault();

    const save = document.getElementById("settings-save");
    const status = document.getElementById("settings-status");
    const timezoneInput = document.getElementById("settings-timezone");
    const values = readSettingsForm();

    status.removeAttribute("data-state");
    timezoneInput.removeAttribute("aria-invalid");

    if (!values.daily_discovery_time) {
        status.dataset.state = "error";
        status.textContent = "Choose a time for the daily discovery.";
        return;
    }

    if (!values.timezone) {
        status.dataset.state = "error";
        status.textContent = "Enter a timezone, for example Africa/Lagos.";
        timezoneInput.setAttribute("aria-invalid", "true");
        return;
    }

    save.disabled = true;
    status.textContent = "Saving…";

    try {
        preferences = await api("/api/preferences", { method: "PUT", body: values });

        settingsBaseline = JSON.stringify(readSettingsForm());
        status.dataset.state = "ok";
        status.textContent = "Saved.";

        updateHero();
        showToast("Settings saved.");

    } catch (error) {
        status.dataset.state = "error";
        status.textContent = error.message;

        if (/timezone/i.test(error.message)) {
            timezoneInput.setAttribute("aria-invalid", "true");
        }

        updateSettingsDirty();
    }
}


/* ---------------------------------------------------------------------
   Assistant
   --------------------------------------------------------------------- */

async function explainDiscovery(id, button) {
    const holder = button.closest("[data-ai-why]");
    const errorLine = button.closest(".assistant")?.querySelector("[data-ai-error]");

    button.disabled = true;
    button.textContent = "Thinking…";

    if (errorLine) errorLine.hidden = true;

    try {
        const data = await api(`/api/discoveries/${id}/explain`, { method: "POST" });
        const cached = discoveryCache.get(id);

        if (cached) cached.why_interesting = data.why_interesting;

        holder.outerHTML = `<p class="assistant-text" data-ai-why>${escapeHTML(data.why_interesting)}</p>`;

    } catch (error) {
        button.disabled = false;
        button.textContent = "Why is this interesting?";

        if (errorLine) {
            errorLine.textContent = error.message;
            errorLine.hidden = false;
        }
    }
}


async function askQuestion(form) {
    const id = form.dataset.aiForm;
    const input = form.elements.question;
    const submit = form.querySelector("button");
    const panel = form.closest(".assistant");
    const answer = panel.querySelector("[data-ai-answer]");
    const errorLine = panel.querySelector("[data-ai-error]");
    const question = input.value.trim();

    if (question.length < 3) return;

    submit.disabled = true;
    submit.textContent = "Thinking…";
    errorLine.hidden = true;

    try {
        const data = await api(`/api/discoveries/${id}/ask`, {
            method: "POST",
            body: { question },
        });

        answer.textContent = data.answer;
        answer.hidden = false;

    } catch (error) {
        errorLine.textContent = error.message;
        errorLine.hidden = false;

    } finally {
        submit.disabled = false;
        submit.textContent = "Ask";
    }
}


/* ---------------------------------------------------------------------
   Events
   --------------------------------------------------------------------- */

document.addEventListener("click", event => {
    const target = event.target;

    const closest = selector => target.closest(selector);

    let element;

    if ((element = closest("[data-discover-category]"))) {
        handleCategoryDiscovery(element.dataset.discoverCategory);
        return;
    }

    if ((element = closest("[data-save-toggle]"))) {
        toggleSave(Number(element.dataset.saveToggle));
        return;
    }

    if ((element = closest("[data-open-discovery]"))) {
        const discovery = discoveryCache.get(Number(element.dataset.openDiscovery));

        if (discovery) openDiscovery(discovery);
        return;
    }

    if ((element = closest(".act[data-act]"))) {
        const id = Number(element.dataset.id);

        if (element.dataset.act === "save") {
            toggleSave(id);
        } else {
            toggleStatus(id, element.dataset.act);
        }

        return;
    }

    if ((element = closest("[data-pick-category]"))) {
        pickCategory(element.dataset.pickCategory);
        return;
    }

    if ((element = closest("[data-interest]"))) {
        element.setAttribute(
            "aria-pressed",
            String(element.getAttribute("aria-pressed") !== "true")
        );
        updateSettingsDirty();
        return;
    }

    if ((element = closest("#settings-daily-enabled"))) {
        element.setAttribute(
            "aria-checked",
            String(element.getAttribute("aria-checked") !== "true")
        );
        syncDailyFields();
        updateSettingsDirty();
        return;
    }

    if ((element = closest("#history-filter button"))) {
        lists.history.status = element.dataset.status;

        document.querySelectorAll("#history-filter button").forEach(button => {
            button.setAttribute(
                "aria-pressed",
                String(button === element)
            );
        });

        loadList("history");
        return;
    }

    if ((element = closest("[data-clear-filters]"))) {
        const key = element.dataset.clearFilters;

        lists[key].query = "";
        lists[key].status = "";

        document.getElementById(`${key}-search`).value = "";

        document.querySelectorAll("#history-filter button").forEach(button => {
            button.setAttribute("aria-pressed", String(button.dataset.status === ""));
        });

        loadList(key);
        return;
    }

    if ((element = closest("[data-retry-list]"))) {
        loadList(element.dataset.retryList);
        return;
    }

    if ((element = closest("#saved-more"))) {
        loadList("saved", { reset: false });
        return;
    }

    if ((element = closest("#history-more"))) {
        loadList("history", { reset: false });
        return;
    }

    if ((element = closest("#delete-data"))) {
        deleteMyData(element);
        return;
    }

    if ((element = closest("[data-ai-explain]"))) {
        explainDiscovery(Number(element.dataset.aiExplain), element);
        return;
    }

    if ((element = closest("[data-back]"))) {
        setActiveView(element.dataset.back);
        return;
    }

    if (closest("[data-daily-now]")) {
        loadDaily("now");
        return;
    }

    if (closest("[data-daily-retry]")) {
        loadDaily(true);
        return;
    }

    if (closest("#retry-discovery")) {
        generateDiscovery(selectedCategory || null);
        return;
    }

    if (closest("#retry-categories")) {
        loadCategories(true);
        return;
    }

    if (closest("[data-surprise]")) {
        returnView = null;
        setActiveView("discover", { focus: false });
        generateDiscovery(null);
        return;
    }

    if ((element = closest("[data-view]"))) {
        returnView = null;
        setActiveView(element.dataset.view);
        return;
    }

    if ((element = closest("[data-navigate]"))) {
        setActiveView(element.dataset.navigate);
    }
});


document.addEventListener("submit", event => {
    const form = event.target;

    if (form.matches("[data-ai-form]")) {
        event.preventDefault();
        askQuestion(form);
    }
});


document.addEventListener("DOMContentLoaded", async () => {
    document.getElementById("generate-discovery")?.addEventListener("click", () => {
        returnView = null;
        generateDiscovery(selectedCategory || null);
    });

    document.getElementById("category-search")?.addEventListener("input", filterCategories);

    ["saved", "history"].forEach(key => {
        document.getElementById(`${key}-search`)?.addEventListener(
            "input",
            debounce(event => {
                lists[key].query = event.target.value.trim();
                loadList(key);
            })
        );
    });

    const settingsForm = document.getElementById("settings-form");

    settingsForm?.addEventListener("submit", saveSettings);
    settingsForm?.addEventListener("input", updateSettingsDirty);
    settingsForm?.addEventListener("change", updateSettingsDirty);

    renderEmptyResult();
    updateHero();

    await loadPreferences();
    loadHome();
});
