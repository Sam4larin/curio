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

function renderDiscovery(discovery) {
    const container = document.getElementById("discovery-result");

    if (!container) return;

    const categoryName = escapeHTML(
        discovery.category?.name || "Discovery"
    );

    const title = escapeHTML(discovery.title);

    const introduction = escapeHTML(
        discovery.introduction
    );

    const readingTime = Number(discovery.estimated_minutes);

    const timeLabel = (
        Number.isInteger(readingTime) && readingTime > 0
    )
        ? `${readingTime} min overview`
        : "Reading time unavailable";

    const resource = discovery.resources?.find(
        item => item.resource_type === "read"
    );

    let resourceHTML = `
        <p class="resource-unavailable">
            No reading link is currently available.
        </p>
    `;

    if (resource?.url) {
        try {
            const resourceURL = new URL(resource.url);

            if (
                resourceURL.protocol === "https:" &&
                resourceURL.hostname === "en.wikipedia.org"
            ) {
                resourceHTML = `
                    <a
                        class="resource-link"
                        href="${escapeHTML(resourceURL.href)}"
                        target="_blank"
                        rel="noopener noreferrer"
                    >
                        Read the original Wikipedia article ↗
                    </a>
                `;
            }
        } catch (error) {
            console.error("Invalid discovery resource URL:", error);
        }
    }

    container.innerHTML = `
        <article class="discovery-result-card">

            <div class="discovery-card-top">
                <span class="category-tag">
                    ${categoryName}
                </span>

                <span class="reading-time">
                    ${escapeHTML(timeLabel)}
                </span>
            </div>

            <p class="eyebrow">YOUR NEW DISCOVERY</p>

            <h2>${title}</h2>

            <p class="discovery-introduction">
                ${introduction}
            </p>

            <div class="discovery-resource">
                <span class="resource-label">START EXPLORING</span>
                ${resourceHTML}
                <p class="resource-attribution">
                    Source: Wikipedia. Open the original article
                    for the complete material and its references.
                </p>
            </div>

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
