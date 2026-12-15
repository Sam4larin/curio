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
        </article>
    `).join("");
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