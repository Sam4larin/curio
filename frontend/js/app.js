const pageTitles = {
    home: "Home",
    discover: "Discover",
    explore: "Explore",
    saved: "Saved discoveries",
    history: "Discovery history",
    settings: "Settings",
};

const categoryIcons = {
    history: "⌛",
    science: "✧",
    geography: "◎",
    culture: "◇",
    food: "♨",
    literature: "▤",
    sports: "⚽",
    technology: "⌘",
    psychology: "◉",
    arts: "✿",
    business: "↗",
    wildcard: "✳",
};

let categories = [];
let categoriesLoaded = false;


// Get the current date using Lagos time.
function displayCurrentDate() {
    const dateElement = document.getElementById("current-date");

    if (!dateElement) return;

    dateElement.textContent = new Intl.DateTimeFormat("en-NG", {
        weekday: "long",
        day: "numeric",
        month: "long",
        year: "numeric",
        timeZone: "Africa/Lagos",
    }).format(new Date());
}


// Escape text before inserting API data into HTML.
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


// Handle application navigation.
function setActiveView(view) {
    if (!pageTitles[view]) return;

    document.querySelectorAll("[data-page]").forEach(page => {
        page.classList.toggle("active", page.dataset.page === view);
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

    if (view === "explore" && !categoriesLoaded) {
        loadCategories();
    }

    window.scrollTo({
        top: 0,
        behavior: "smooth",
    });
}


// Get the category icon.
function getCategoryIcon(slug) {
    return categoryIcons[slug] || "✳";
}


// Display category cards.

function renderCategories(items) {
    const categoryGrid = document.getElementById("categories-grid");
    const resultCount = document.getElementById("category-result-count");

    if (!categoryGrid || !resultCount) return;

    resultCount.textContent =
        `${items.length} ${items.length === 1 ? "category" : "categories"}`;

    if (items.length === 0) {
        categoryGrid.innerHTML = `
            <p class="empty-search">
                No categories match your search.
                Try another word.
            </p>
        `;

        return;
    }

    categoryGrid.innerHTML = items.map(category => `
        <article class="category-card">
            <div class="category-icon">
                ${escapeHTML(getCategoryIcon(category.slug))}
            </div>

            <h3>${escapeHTML(category.name)}</h3>

            <p>${escapeHTML(category.description)}</p>

            <button
                class="category-action"
                data-discover-category="${escapeHTML(category.slug)}"
                type="button"
            >
                Discover this topic →
            </button>
        </article>
    `).join("");
}



function populateDiscoveryCategorySelect() {
    const select = document.getElementById("discovery-category");

    if (!select) return;

    const previousValue = select.value;

    select.innerHTML = `
        <option value="">Any category</option>
        ${categories.map(category => `
            <option value="${escapeHTML(category.slug)}">
                ${escapeHTML(category.name)}
            </option>
        `).join("")}
    `;

    if (categories.some(category => category.slug === previousValue)) {
        select.value = previousValue;
    }
}



// Filter the category list.
function filterCategories() {
    const searchInput = document.getElementById("category-search");

    if (!searchInput) return;

    const searchTerm = searchInput.value.trim().toLowerCase();

    const filteredCategories = categories.filter(category => {
        return (
            category.name.toLowerCase().includes(searchTerm) ||
            category.description.toLowerCase().includes(searchTerm)
        );
    });

    renderCategories(filteredCategories);
}


// Retrieve categories from the FastAPI backend.
async function loadCategories(forceRefresh = false) {
    const categoryGrid = document.getElementById("categories-grid");
    const resultCount = document.getElementById("category-result-count");

    if (!categoryGrid || !resultCount) return;

    if (categoriesLoaded && !forceRefresh) {
        filterCategories();
        return;
    }

    categoryGrid.innerHTML = `
        <p class="loading-message">Loading your categories...</p>
    `;

    resultCount.textContent = "Loading categories...";

    try {
        const response = await fetch("/api/categories");

        if (!response.ok) {
            throw new Error(`Request failed: ${response.status}`);
        }

        const data = await response.json();

        if (!Array.isArray(data)) {
            throw new Error("Unexpected category response.");
        }

        categories = data;
        categoriesLoaded = true;
        populateDiscoveryCategorySelect();


        const categoryCount = document.getElementById("category-count");

        if (categoryCount) {
            categoryCount.textContent = categories.length;
        }

        filterCategories();

    } catch (error) {
        console.error("Unable to load categories:", error);

        resultCount.textContent = "Categories unavailable";

        categoryGrid.innerHTML = `
            <div class="error-message">
                <p>We couldn't load your categories.</p>
                <button class="text-button" id="retry-categories">
                    Try again →
                </button>
            </div>
        `;

        const retryButton = document.getElementById("retry-categories");

        if (retryButton) {
            retryButton.addEventListener("click", () => {
                loadCategories(true);
            });
        }
    }
}


// Handle all navigation clicks.

document.addEventListener("click", event => {
    const categoryButton = event.target.closest(
        "[data-discover-category]"
    );

    if (categoryButton) {
        const categorySlug =
            categoryButton.dataset.discoverCategory;

        const categorySelect = document.getElementById(
            "discovery-category"
        );

        if (categorySelect) {
            categorySelect.value = categorySlug;
        }

        setActiveView("discover");
        generateDiscovery(categorySlug);

        return;
    }

    const viewButton = event.target.closest("[data-view]");

    if (viewButton) {
        setActiveView(viewButton.dataset.view);
        return;
    }

    const navigateButton = event.target.closest("[data-navigate]");

    if (navigateButton) {
        setActiveView(navigateButton.dataset.navigate);
    }
});


const generateButton = document.getElementById("generate-discovery");

if (generateButton) {
    generateButton.addEventListener("click", () => {
        const categorySelect = document.getElementById(
            "discovery-category"
        );

        const categorySlug = categorySelect?.value || null;

        generateDiscovery(categorySlug);
    });
}



// Handle category search.
const categorySearch = document.getElementById("category-search");

if (categorySearch) {
    categorySearch.addEventListener("input", filterCategories);
}


// Start the application.
document.addEventListener("DOMContentLoaded", () => {
    displayCurrentDate();
    loadCategories();
});

// Validate external resource URLs before displaying links or embeds.
function getSafeResourceURL(rawURL) {
    if (!rawURL) return null;

    try {
        const url = new URL(rawURL);

        const allowedHosts = [
            "en.wikipedia.org",
            "www.wikidata.org",
            "wikidata.org",
            "openlibrary.org",
            "www.openlibrary.org",
            "youtube.com",
            "www.youtube.com",
            "youtu.be",
        ];

        if (
            url.protocol !== "https:" ||
            !allowedHosts.includes(url.hostname.toLowerCase())
        ) {
            return null;
        }

        return url;

    } catch (error) {
        return null;
    }
}


// Extract materials and numbered instructions from activity resources.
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
            sections.materials.push(
                value.replace(/^-\s*/, "")
            );
        }

        if (currentSection === "steps") {
            sections.steps.push(
                value.replace(/^\d+\.\s*/, "")
            );
        }
    });

    return sections;
}


// Extract book classification and publication details.
function parseBookMetadata(resource, introduction) {
    const introParts = String(introduction || "").split(/\n\s*\n/);

    const metadata = String(
        resource?.description || introParts[1] || ""
    );

    const parts = metadata.split("·").map(
        item => item.trim()
    );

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


// Render a discovery according to its content type and source.
function renderDiscovery(discovery) {
    const container = document.getElementById("discovery-result");

    if (!container) return;

    const resources = Array.isArray(discovery.resources)
        ? discovery.resources
        : [];

    const resource = resources[0] || null;

    const contentType = discovery.content_type || "read";

    const categoryName = escapeHTML(
        discovery.category?.name || "Discovery"
    );

    const title = escapeHTML(discovery.title || "Untitled discovery");

    const introduction = String(
        discovery.introduction || ""
    );

    const sourceName = escapeHTML(
        resource?.source_name || "Curio"
    );

    const readingTime = Number(discovery.estimated_minutes);

    let typeLabel = "READ";
    let durationLabel = (
        Number.isInteger(readingTime) && readingTime > 0
    )
        ? `${readingTime} min overview`
        : "Explore this discovery";

    if (contentType === "watch") {
        typeLabel = "WATCH";
        durationLabel = "Video discovery";
    }

    if (contentType === "do") {
        typeLabel = "DO";

        durationLabel = (
            Number.isInteger(readingTime) && readingTime > 0
        )
            ? `${readingTime} min activity`
            : "Practical activity";
    }

    let bodyHTML = `
        <div class="discovery-body">
            <p class="discovery-introduction">
                ${escapeHTML(introduction)}
            </p>
        </div>
    `;

    let resourceHTML = `
        <div class="discovery-resource">
            <span class="resource-label">EXPLORE FURTHER</span>
            <p class="resource-unavailable">
                No external resource is currently available.
            </p>
        </div>
    `;


    // BOOK DISCOVERIES
    if (
        contentType === "read" &&
        resource?.source_name === "Open Library"
    ) {
        const book = parseBookMetadata(
            resource,
            introduction
        );

        const classification = escapeHTML(
            book.classification
        );

        const access = escapeHTML(book.access);

        const publication = escapeHTML(book.publication);
        const author = escapeHTML(book.author);

        const bookSummary = book.summary
            ? escapeHTML(book.summary)
            : "Explore this book and discover more about it.";

        const safeURL = getSafeResourceURL(resource.url);

        bodyHTML = `
            <div class="book-information">

                <div class="book-badges">
                    <span class="book-era-badge">
                        ${classification}
                    </span>

                    <span class="book-access-badge">
                        ${access}
                    </span>
                </div>

                ${publication || author ? `
                    <div class="book-metadata">
                        ${publication
                            ? `<span>${publication}</span>`
                            : ""}
                        ${author
                            ? `<span>${author}</span>`
                            : ""}
                    </div>
                ` : ""}

                <p class="discovery-introduction">
                    ${bookSummary}
                </p>

            </div>
        `;

        if (safeURL) {
            resourceHTML = `
                <div class="discovery-resource">
                    <span class="resource-label">EXPLORE THIS BOOK</span>

                    <a
                        class="resource-link"
                        href="${escapeHTML(safeURL.href)}"
                        target="_blank"
                        rel="noopener noreferrer"
                    >
                        View book and reading options →
                    </a>

                    <p class="resource-attribution">
                        Book information provided by Open Library.
                    </p>
                </div>
            `;
        }
    }


    // YOUTUBE VIDEO DISCOVERIES
    else if (
        contentType === "watch" &&
        resource?.resource_type === "watch"
    ) {
        const safeURL = getSafeResourceURL(resource.url);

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

        if (
            videoId &&
            /^[A-Za-z0-9_-]{6,20}$/.test(videoId)
        ) {
            bodyHTML = `
                <div class="discovery-video">
                    <div class="video-frame">
                        <iframe
                            src="https://www.youtube-nocookie.com/embed/${escapeHTML(videoId)}"
                            title="${title}"
                            loading="lazy"
                            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                            referrerpolicy="strict-origin-when-cross-origin"
                            allowfullscreen
                        ></iframe>
                    </div>

                    <p class="discovery-introduction">
                        ${escapeHTML(introduction)}
                    </p>
                </div>
            `;

            resourceHTML = `
                <div class="discovery-resource">
                    <span class="resource-label">WATCH VIDEO</span>

                    <a
                        class="resource-link"
                        href="${escapeHTML(safeURL.href)}"
                        target="_blank"
                        rel="noopener noreferrer"
                    >
                        Open video on YouTube →
                    </a>

                    <p class="resource-attribution">
                        Video provided by YouTube.
                    </p>
                </div>
            `;
        }
    }


    // PRACTICAL ACTIVITY DISCOVERIES
    else if (
        contentType === "do" &&
        resource?.resource_type === "activity"
    ) {
        const activity = parseActivityDescription(
            resource.description
        );

        const materialsHTML = activity.materials.length
            ? `
                <section class="activity-section">
                    <h3>Materials</h3>

                    <ul>
                        ${activity.materials.map(item => `
                            <li>${escapeHTML(item)}</li>
                        `).join("")}
                    </ul>
                </section>
            `
            : "";

        const stepsHTML = activity.steps.length
            ? `
                <section class="activity-section">
                    <h3>Instructions</h3>

                    <ol>
                        ${activity.steps.map(step => `
                            <li>${escapeHTML(step)}</li>
                        `).join("")}
                    </ol>
                </section>
            `
            : "";

        bodyHTML = `
            <div class="activity-information">

                <p class="discovery-introduction">
                    ${escapeHTML(introduction)}
                </p>

                ${materialsHTML}
                ${stepsHTML}

                ${!activity.materials.length && !activity.steps.length
                    ? `
                        <p class="resource-unavailable">
                            Activity instructions are unavailable.
                        </p>
                    `
                    : ""}

            </div>
        `;

        resourceHTML = `
            <div class="activity-source">
                <span class="resource-label">ACTIVITY BY CURIO</span>
                <p>
                    A practical discovery selected from Curio's activity collection.
                </p>
            </div>
        `;
    }


    // OTHER READING DISCOVERIES
    else if (resource?.resource_type === "read") {
        const safeURL = getSafeResourceURL(resource.url);

        let linkLabel = "Explore this discovery →";

        if (safeURL) {
            if (safeURL.hostname === "en.wikipedia.org") {
                linkLabel = "Read the full Wikipedia article →";
            } else if (
                safeURL.hostname === "www.wikidata.org" ||
                safeURL.hostname === "wikidata.org"
            ) {
                linkLabel = "Explore this Wikidata entry →";
            } else if (
                safeURL.hostname === "openlibrary.org" ||
                safeURL.hostname === "www.openlibrary.org"
            ) {
                linkLabel = "View on Open Library →";
            }

            resourceHTML = `
                <div class="discovery-resource">
                    <span class="resource-label">START EXPLORING</span>

                    <a
                        class="resource-link"
                        href="${escapeHTML(safeURL.href)}"
                        target="_blank"
                        rel="noopener noreferrer"
                    >
                        ${linkLabel}
                    </a>

                    <p class="resource-attribution">
                        Source: ${sourceName}
                    </p>
                </div>
            `;
        }
    }


    container.innerHTML = `
        <article class="discovery-result-card">

            <div class="discovery-card-top">

                <div class="discovery-labels">
                    <span class="category-tag">
                        ${categoryName}
                    </span>

                    <span class="discovery-type-tag type-${escapeHTML(contentType)}">
                        ${typeLabel}
                    </span>
                </div>

                <span class="reading-time">
                    ${escapeHTML(durationLabel)}
                </span>

            </div>

            <p class="eyebrow">YOUR NEW DISCOVERY</p>

            <h2>${title}</h2>

            ${bodyHTML}

            ${resourceHTML}

        </article>
    `;

    container.setAttribute("aria-busy", "false");

    container.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
    });
}

async function generateDiscovery(categorySlug = null) {
    const button = document.getElementById("generate-discovery");
    const container = document.getElementById("discovery-result");

    if (!button || !container) return;

    if (button.disabled) return;

    button.disabled = true;
    button.textContent = "Finding something interesting...";

    container.setAttribute("aria-busy", "true");

    container.innerHTML = `
        <div class="discovery-loading">
            <div class="loading-symbol">✳</div>
            <h3>Exploring the world of knowledge...</h3>
            <p>Curio is looking for something new for you.</p>
        </div>
    `;

    try {
        const query = categorySlug
            ? `?category_slug=${encodeURIComponent(categorySlug)}`
            : "";

        const response = await fetch(
            `/api/discoveries/random${query}`,
            {
                method: "POST",
                headers: {
                    "Accept": "application/json",
                },
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || "Unable to generate a discovery."
            );
        }

        renderDiscovery(data);

    } catch (error) {
        console.error("Discovery generation failed:", error);

        container.innerHTML = `
            <div class="discovery-error">
                <h3>We couldn't find a discovery right now.</h3>
                <p>${escapeHTML(error.message)}</p>
                <button
                    class="text-button"
                    id="retry-discovery"
                    type="button"
                >
                    Try again →
                </button>
            </div>
        `;

        container.setAttribute("aria-busy", "false");

        const retryButton = document.getElementById("retry-discovery");

        if (retryButton) {
            retryButton.addEventListener("click", () => {
                generateDiscovery(categorySlug);
            });
        }

    } finally {
        button.disabled = false;
        button.innerHTML = "Surprise me <span>→</span>";
    }
}
