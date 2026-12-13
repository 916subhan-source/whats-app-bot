"""
Customer-Facing Online Ordering Website for Cherry Peri Fast Food
Redesigned with distinctive editorial street-food typography, warm charcoal/saffron/crimson palette,
live GPS auto-detect modal, 86 per-item photos, variant quick-pick, and WhatsApp/POS/Supabase checkout.
"""


def render_store_html() -> str:
    return r"""<!DOCTYPE html>
<html lang="en" class="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Cherry Peri Fast Food — Order Fresh in D.I. Khan</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Oswald:wght@600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    <script src="https://cdn.tailwindcss.com"></script>
    <script>
        tailwind.config = {
            darkMode: 'class',
            theme: {
                extend: {
                    fontFamily: {
                        display: ['"Oswald"', 'sans-serif'],
                        sans: ['"Plus Jakarta Sans"', 'system-ui', 'sans-serif'],
                    },
                    colors: {
                        ember: { 50: '#fff1f2', 500: '#f43f5e', 600: '#e11d48', 700: '#be123c' },
                        charcoal: { 800: '#1c1816', 900: '#14110f', 950: '#0c0a09' },
                        cream: { 50: '#faf7f2', 100: '#f3ede2' }
                    }
                }
            }
        };
        if (typeof gsap !== 'undefined') {
            gsap.from('header', { y: -12, opacity: 0, duration: 0.45, ease: 'power2.out' });
            gsap.from('#hero-3d-grid > div', { scale: 0.92, opacity: 0, y: 20, stagger: 0.1, duration: 0.65, ease: 'power3.out' });
        }
        const heroGrid = document.getElementById('hero-3d-grid');
        if (heroGrid && window.matchMedia('(pointer: fine)').matches) {
            heroGrid.addEventListener('mousemove', (e) => {
                const r = heroGrid.getBoundingClientRect();
                const x = ((e.clientX - r.left) / r.width - 0.5) * 10;
                const y = ((e.clientY - r.top) / r.height - 0.5) * -10;
                heroGrid.style.transform = `perspective(1000px) rotateX(${y}deg) rotateY(${x}deg)`;
            });
            heroGrid.addEventListener('mouseleave', () => {
                heroGrid.style.transform = 'perspective(1000px) rotateX(0deg) rotateY(0deg)';
            });
        }
    </script>
    <style>
        body { font-family: 'Plus Jakarta Sans', system-ui, sans-serif; }
        .font-display { font-family: 'Oswald', sans-serif; letter-spacing: 0.02em; }
        .scrollbar-thin::-webkit-scrollbar { height: 5px; width: 5px; }
        .scrollbar-thin::-webkit-scrollbar-thumb { background: rgba(168,162,158,0.35); border-radius: 999px; }
        .cat-pill.active {
            background: linear-gradient(135deg, #facc15, #eab308);
            color: #0c0a09;
            border-color: transparent;
            box-shadow: 0 6px 18px rgba(250,204,21,0.35);
        }
        .cherry-pattern {
            background-color: #eab308;
            background-image: url('/static/pattern.svg');
            background-size: 220px 220px;
        }
        .cherry-pattern-dark {
            background-image: url('/static/pattern.svg');
            background-size: 220px 220px;
        }
        @keyframes fadeUp {
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        .animate-fade-up { animation: fadeUp 0.45s cubic-bezier(0.16, 1, 0.3, 1) both; }
        @keyframes movingY {
            0%, 100% { transform: translateY(0); }
            50% { transform: translateY(-12px); }
        }
        .animate-movingY { animation: movingY 3s ease-in-out infinite; }
    </style>
    <script src="https://unpkg.com/scrollreveal"></script>
    <script src="https://unpkg.com/lenis@1.1.18/dist/lenis.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/gsap.min.js"></script>
</head>
<body class="bg-cream-50 dark:bg-charcoal-950 text-stone-900 dark:text-stone-100 min-h-screen transition-colors">

    <!-- Sticky Navbar -->
    <header class="sticky top-0 z-40 bg-cream-50/90 dark:bg-charcoal-950/90 backdrop-blur-xl border-b border-stone-200/80 dark:border-stone-800/80">
        <div class="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
            <a href="/" class="flex items-center gap-3 shrink-0 group">
                <img src="/static/logo.svg" alt="Cherry Peri Logo" class="w-10 h-10 rounded-2xl shadow-lg shadow-ember-600/25 group-hover:scale-105 transition">
                <div>
                    <div class="font-display font-extrabold text-lg tracking-tight leading-none">CHERRY PERI</div>
                    <div class="text-[10px] font-bold uppercase tracking-[0.18em] text-ember-600 dark:text-amber-400 mt-0.5">Fast Food Kitchen</div>
                </div>
            </a>

            <div class="hidden md:flex flex-1 max-w-md relative">
                <span class="absolute left-3.5 top-1/2 -translate-y-1/2 text-stone-400 text-sm">🔍</span>
                <input id="store-search" type="text" oninput="filterStoreItems()" placeholder="Search Zinger, Deal 4, Malai Boti, Shawarma..."
                       class="w-full bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 rounded-2xl pl-10 pr-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ember-500/40">
            </div>

            <div class="flex items-center gap-1.5 sm:gap-2">
                <button id="loc-status-btn" type="button" onclick="openLocationModal()"
                        class="inline-flex items-center gap-1 px-2.5 sm:px-3 py-2 rounded-xl text-[11px] sm:text-xs font-bold bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 hover:border-emerald-500/60 transition">
                    <span id="loc-badge-icon">📍</span>
                    <span id="loc-badge-text" class="hidden sm:inline">Live Location</span>
                    <span class="sm:hidden">GPS</span>
                </button>
                <button type="button" onclick="toggleTheme()" title="Toggle Light/Dark"
                        class="p-2 rounded-xl bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 text-sm hover:border-stone-400 transition">🌓</button>
                <button type="button" onclick="openCartDrawer()"
                        class="relative inline-flex items-center gap-2 px-4 py-2 rounded-2xl bg-gradient-to-r from-yellow-400 to-amber-500 hover:from-yellow-300 hover:to-amber-400 text-charcoal-950 font-black text-sm shadow-lg shadow-yellow-400/25 active:scale-95 transition">
                    <span>🛒</span>
                    <span>Order</span>
                    <span id="nav-cart-count" class="px-1.5 py-0.5 text-[11px] font-black bg-charcoal-950 text-yellow-400 rounded-full">0</span>
                </button>
            </div>
        </div>
        <!-- Mobile search -->
        <div class="md:hidden px-4 pb-2.5">
            <div class="relative">
                <span class="absolute left-3.5 top-1/2 -translate-y-1/2 text-stone-400 text-xs">🔍</span>
                <input id="store-search-mobile" type="text" oninput="syncMobileSearch(this.value)" placeholder="Search menu items..."
                       class="w-full bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 rounded-xl pl-9 pr-4 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-ember-500/40">
            </div>
        </div>
    </header>

    <!-- Editorial Street-Food Hero (Sleek Dark Charcoal & Golden Yellow + Solar Flare Glow) -->
    <section class="relative overflow-hidden bg-charcoal-950 text-white border-b border-stone-800">
        <div class="absolute inset-0 bg-[radial-gradient(circle_at_top_right,rgba(250,204,21,0.20),transparent_55%),radial-gradient(circle_at_bottom_left,rgba(220,38,38,0.16),transparent_50%)] pointer-events-none animate-pulse"></div>
        <div class="absolute -top-24 -right-24 w-96 h-96 rounded-full border border-yellow-400/20 blur-xl bg-amber-500/10 pointer-events-none animate-movingY"></div>
        <div class="max-w-7xl mx-auto px-4 py-10 sm:py-16 relative grid lg:grid-cols-12 gap-8 items-center">
            <div class="lg:col-span-7 space-y-5 animate-fade-up">
                <div class="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-yellow-400/10 border border-yellow-400/25 text-yellow-300 text-xs font-bold">
                    <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
                    <span>Kitchen Open Now • Instant WhatsApp & POS Sync</span>
                </div>
                <h1 class="font-display text-5xl sm:text-6xl lg:text-7xl font-bold uppercase tracking-wide leading-[1.02]">
                    CRISPY ZINGERS.<br>
                    <span class="text-yellow-400">HOT TO YOUR DOOR.</span>
                </h1>
                <p class="text-stone-300 text-sm sm:text-base max-w-xl leading-relaxed">
                    D.I. Khan's favorite crispy Zingers, wood-fired Tikka & Malai Boti pizzas, flaky Paratha Rolls, and 26 value Deals — prepared fresh on order.
                </p>
                <div class="flex flex-wrap items-center gap-6 pt-1 text-xs font-bold text-stone-300">
                    <span class="flex items-center gap-1.5"><span class="text-yellow-400 text-base">🍴</span> Delicious</span>
                    <span class="flex items-center gap-1.5"><span class="text-yellow-400 text-base">💧</span> Fresh</span>
                    <span class="flex items-center gap-1.5"><span class="text-yellow-400 text-base">🌿</span> 100% Halal</span>
                </div>
                <div class="flex flex-wrap items-center gap-3 pt-2">
                    <a href="#menu-section" onclick="selectCategory('deals')"
                       class="px-6 py-3 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-charcoal-950 font-black text-sm shadow-lg shadow-yellow-400/20 transition active:scale-95">
                        🌟 Explore 26 Deals
                    </a>
                    <a href="#menu-section"
                       class="px-5 py-3 rounded-xl bg-white/10 hover:bg-white/15 border border-white/15 font-bold text-sm transition">
                        🍕 Browse Full Menu
                    </a>
                    <button type="button" onclick="openLocationModal()"
                            class="px-4 py-3 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-400/30 text-emerald-300 font-bold text-xs transition">
                        📍 Pin Live GPS
                    </button>
                </div>
            </div>

            <!-- 4-Item Floating Hero Grid (3D Perspective) -->
            <div id="hero-3d-grid" class="lg:col-span-5 grid grid-cols-2 gap-3.5 animate-movingY" style="perspective: 1000px; transform-style: preserve-3d;">
                <div class="relative rounded-2xl overflow-hidden border border-yellow-400/25 shadow-2xl group">
                    <img src="/static/items/pz_sp_med.jpg" alt="Special Pizza" class="h-36 sm:h-44 w-full object-cover group-hover:scale-105 transition duration-500">
                    <div class="absolute inset-x-0 bottom-0 p-2.5 bg-gradient-to-t from-black/85 to-transparent text-xs font-extrabold">🍕 Special Pizzas</div>
                </div>
                <div class="relative rounded-2xl overflow-hidden border border-yellow-400/25 shadow-2xl group mt-4">
                    <img src="/static/items/deal_1.jpg" alt="Value Deals" class="h-36 sm:h-44 w-full object-cover group-hover:scale-105 transition duration-500">
                    <div class="absolute inset-x-0 bottom-0 p-2.5 bg-gradient-to-t from-black/85 to-transparent text-xs font-extrabold">🌟 26 Value Deals</div>
                </div>
                <div class="relative rounded-2xl overflow-hidden border border-yellow-400/25 shadow-2xl group">
                    <img src="/static/items/pr_chicken.jpg" alt="Paratha Roll" class="h-36 sm:h-44 w-full object-cover group-hover:scale-105 transition duration-500">
                    <div class="absolute inset-x-0 bottom-0 p-2.5 bg-gradient-to-t from-black/85 to-transparent text-xs font-extrabold">🌯 Paratha Rolls</div>
                </div>
                <div class="relative rounded-2xl overflow-hidden border border-yellow-400/25 shadow-2xl group mt-4">
                    <img src="/static/items/sh_chicken.jpg" alt="Chicken Shawarma" class="h-36 sm:h-44 w-full object-cover group-hover:scale-105 transition duration-500">
                    <div class="absolute inset-x-0 bottom-0 p-2.5 bg-gradient-to-t from-black/85 to-transparent text-xs font-extrabold">🌯 Chicken Shawarma</div>
                </div>
            </div>
        </div>
    </section>

    <!-- BurgerLandingPage Category Highlight Cards -->
    <section id="category" class="max-w-7xl mx-auto px-4 pt-8 pb-4">
        <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div class="sr-card bg-white dark:bg-charcoal-900 border border-yellow-400/40 rounded-2xl p-4 flex items-center gap-4 shadow-lg hover:-translate-y-1 transition">
                <img src="/static/items/b_zinger.jpg" alt="Burgers" class="w-20 h-20 rounded-xl object-cover shadow-md shrink-0">
                <div>
                    <h3 class="font-display text-lg font-extrabold uppercase text-yellow-500 dark:text-yellow-400">Crispy Burgers</h3>
                    <p class="text-xs font-medium text-stone-500 dark:text-stone-400 mt-0.5">Zinger, Tower & Anda Shami</p>
                    <a href="#menu-section" onclick="selectCategory('burgers')" class="inline-block mt-2 text-xs font-extrabold text-charcoal-950 dark:text-white hover:text-yellow-400 underline">Order Now →</a>
                </div>
            </div>
            <div class="sr-card bg-white dark:bg-charcoal-900 border border-red-500/40 rounded-2xl p-4 flex items-center gap-4 shadow-lg hover:-translate-y-1 transition">
                <img src="/static/items/pz_sp_med.jpg" alt="Pizzas" class="w-20 h-20 rounded-xl object-cover shadow-md shrink-0">
                <div>
                    <h3 class="font-display text-lg font-extrabold uppercase text-red-500 dark:text-red-400">Special Pizzas</h3>
                    <p class="text-xs font-medium text-stone-500 dark:text-stone-400 mt-0.5">Tikka, Fajita & Malai Boti</p>
                    <a href="#menu-section" onclick="selectCategory('pizza_special')" class="inline-block mt-2 text-xs font-extrabold text-charcoal-950 dark:text-white hover:text-yellow-400 underline">Order Now →</a>
                </div>
            </div>
            <div class="sr-card bg-white dark:bg-charcoal-900 border border-emerald-500/40 rounded-2xl p-4 flex items-center gap-4 shadow-lg hover:-translate-y-1 transition">
                <img src="/static/items/deal_1.jpg" alt="Deals" class="w-20 h-20 rounded-xl object-cover shadow-md shrink-0">
                <div>
                    <h3 class="font-display text-lg font-extrabold uppercase text-emerald-500 dark:text-emerald-400">26 Value Deals</h3>
                    <p class="text-xs font-medium text-stone-500 dark:text-stone-400 mt-0.5">Combo meals for family & friends</p>
                    <a href="#menu-section" onclick="selectCategory('deals')" class="inline-block mt-2 text-xs font-extrabold text-charcoal-950 dark:text-white hover:text-yellow-400 underline">Explore Deals →</a>
                </div>
            </div>
        </div>
    </section>

    <!-- BurgerLandingPage Promo Banners -->
    <section id="promo" class="max-w-7xl mx-auto px-4 py-6">
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div class="sr-promo bg-charcoal-900 border border-yellow-400/20 rounded-2xl p-6 flex flex-col sm:flex-row items-center gap-5 shadow-xl">
                <img src="/static/items/deal_4.jpg" alt="Deal Promo" class="w-28 h-28 rounded-2xl object-cover shadow-lg shrink-0 animate-movingY">
                <div class="space-y-2 text-center sm:text-left">
                    <span class="text-xs font-black uppercase tracking-wider text-yellow-400">🔥 Payday & Family Promo</span>
                    <h3 class="font-display text-xl font-extrabold text-white">SAVE BIG ON 26 COMBO DEALS</h3>
                    <p class="text-xs text-stone-400">Freshly fried Zingers, loaded fries, pizzas & chilled drinks bundled for maximum value.</p>
                    <a href="#menu-section" onclick="selectCategory('deals')" class="inline-block text-xs font-black text-yellow-400 hover:underline">Grab a Deal →</a>
                </div>
            </div>
            <div class="sr-promo bg-charcoal-900 border border-red-500/20 rounded-2xl p-6 flex flex-col sm:flex-row items-center gap-5 shadow-xl">
                <img src="/static/items/pr_chicken.jpg" alt="Paratha Roll" class="w-28 h-28 rounded-2xl object-cover shadow-lg shrink-0 animate-movingY">
                <div class="space-y-2 text-center sm:text-left">
                    <span class="text-xs font-black uppercase tracking-wider text-red-400">⚡ Express Kitchen</span>
                    <h3 class="font-display text-xl font-extrabold text-white">FREE DELIVERY IN D.I. KHAN</h3>
                    <p class="text-xs text-stone-400">Hot Paratha Rolls, Shawarmas & Pizzas delivered to your doorstep in 30–45 minutes.</p>
                    <a href="#menu-section" onclick="selectCategory('paratha_roll')" class="inline-block text-xs font-black text-yellow-400 hover:underline">Order Roll Now →</a>
                </div>
            </div>
        </div>
    </section>

    <!-- BurgerLandingPage About Section -->
    <section id="about" class="max-w-7xl mx-auto px-4 py-8">
        <div class="bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 rounded-3xl p-6 sm:p-8 grid lg:grid-cols-12 gap-8 items-center shadow-lg">
            <div class="lg:col-span-5 sr-about-img">
                <img src="/static/items/deal_1.jpg" alt="Cherry Peri Kitchen" class="w-full h-64 sm:h-72 object-cover rounded-2xl shadow-xl">
            </div>
            <div class="lg:col-span-7 space-y-4 sr-about-text">
                <span class="text-xs font-black uppercase tracking-widest text-red-600 dark:text-yellow-400">About Cherry Peri</span>
                <h2 class="font-display text-2xl sm:text-3xl font-extrabold leading-tight">
                    FIND FOOD AND DRINKS, ALL-IN-ONE PLACE FOR YOUR BEST TASTE.
                </h2>
                <p class="text-sm text-stone-600 dark:text-stone-400 leading-relaxed">
                    Located opposite Stylo Shopping Center on Circular Road, D.I. Khan — we prepare every burger, pizza, shawarma, and paratha roll fresh on order with 100% halal ingredients.
                </p>
                <ul class="grid grid-cols-2 gap-2.5 text-xs font-bold pt-1">
                    <li class="flex items-center gap-2"><span class="text-yellow-500">✔</span> Best Price in D.I. Khan</li>
                    <li class="flex items-center gap-2"><span class="text-yellow-500">✔</span> Fresh Ingredients Daily</li>
                    <li class="flex items-center gap-2"><span class="text-yellow-500">✔</span> 100% Halal Kitchen</li>
                    <li class="flex items-center gap-2"><span class="text-yellow-500">✔</span> Fast Doorstep Delivery</li>
                </ul>
            </div>
        </div>
    </section>

    <!-- Main Menu Section -->
    <main id="menu-section" class="max-w-7xl mx-auto px-3 sm:px-4 py-5 sm:py-7">
        <!-- Popular Picks Strip -->
        <section class="mb-6">
            <div class="flex items-center justify-between mb-3">
                <h2 class="font-display text-base sm:text-lg font-extrabold tracking-tight flex items-center gap-2">
                    <span>🔥</span><span>Popular in D.I. Khan</span>
                </h2>
                <span class="text-[11px] font-bold text-stone-400">Tap to quick-add</span>
            </div>
            <div id="popular-strip" class="flex gap-3 overflow-x-auto pb-2 scrollbar-thin"></div>
        </section>

        <!-- Sticky Category Pills -->
        <div class="sticky top-[106px] md:top-[65px] z-30 bg-cream-50/95 dark:bg-charcoal-950/95 backdrop-blur-xl py-2.5 sm:py-3 -mx-3 sm:-mx-4 px-3 sm:px-4 border-b border-stone-200/80 dark:border-stone-800/80 mb-5">
            <div id="store-cat-pills" class="flex items-center gap-2 overflow-x-auto pb-1 scrollbar-thin">
                <button onclick="selectCategory('all', this)" class="cat-pill active px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap border border-stone-200 dark:border-stone-800 transition">🌟 All Items</button>
                <button onclick="selectCategory('deals', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🌟 Deals (1–26)</button>
                <button onclick="selectCategory('pizza_regular', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🍕 Regular Pizzas</button>
                <button onclick="selectCategory('pizza_special', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🍕 Special Pizzas</button>
                <button onclick="selectCategory('burgers', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🍔 Burgers</button>
                <button onclick="selectCategory('shawarma', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🌯 Shawarma</button>
                <button onclick="selectCategory('paratha_roll', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🌯 Paratha Rolls</button>
                <button onclick="selectCategory('wraps', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🌯 Wraps</button>
                <button onclick="selectCategory('pasta', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🍝 Pasta</button>
                <button onclick="selectCategory('sandwich', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🥪 Sandwiches</button>
                <button onclick="selectCategory('fries', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🍟 Fries</button>
                <button onclick="selectCategory('wings_nuggets', this)" class="cat-pill px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 transition">🍗 Wings & Nuggets</button>
            </div>
        </div>

        <!-- Menu Grid -->
        <div id="store-menu-grid" class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3.5 sm:gap-4">
            <div class="col-span-full py-16 text-center text-stone-400 text-sm">Loading menu...</div>
        </div>
    </main>

    <!-- BurgerLandingPage Customer Reviews -->
    <section id="review" class="bg-stone-100 dark:bg-charcoal-900/70 border-y border-stone-200 dark:border-stone-800 py-10">
        <div class="max-w-7xl mx-auto px-4">
            <div class="text-center max-w-lg mx-auto mb-7">
                <h2 class="font-display text-2xl sm:text-3xl font-extrabold uppercase">Customer Reviews</h2>
                <p class="text-xs text-stone-500 dark:text-stone-400 mt-1">What food lovers in D.I. Khan say about Cherry Peri</p>
            </div>
            <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div class="sr-review bg-white dark:bg-charcoal-950 border border-stone-200 dark:border-stone-800 rounded-2xl p-5 space-y-3 shadow">
                    <p class="text-xs text-stone-600 dark:text-stone-300 leading-relaxed">"Best Zinger Burger and Malai Boti Pizza in D.I. Khan! Always arrives hot and crispy."</p>
                    <div class="flex items-center justify-between pt-2 border-t border-stone-100 dark:border-stone-800">
                        <div>
                            <p class="text-xs font-extrabold">Hamza Khan</p>
                            <p class="text-[11px] text-stone-400">Circular Road</p>
                        </div>
                        <span class="text-yellow-400 text-xs">★★★★★</span>
                    </div>
                </div>
                <div class="sr-review bg-white dark:bg-charcoal-950 border border-stone-200 dark:border-stone-800 rounded-2xl p-5 space-y-3 shadow">
                    <p class="text-xs text-stone-600 dark:text-stone-300 leading-relaxed">"The 26 Deals are super pocket-friendly for family dinners. Delivery was under 35 minutes!"</p>
                    <div class="flex items-center justify-between pt-2 border-t border-stone-100 dark:border-stone-800">
                        <div>
                            <p class="text-xs font-extrabold">Ayesha Tariq</p>
                            <p class="text-[11px] text-stone-400">Cantt, D.I. Khan</p>
                        </div>
                        <span class="text-yellow-400 text-xs">★★★★★</span>
                    </div>
                </div>
                <div class="sr-review bg-white dark:bg-charcoal-950 border border-stone-200 dark:border-stone-800 rounded-2xl p-5 space-y-3 shadow">
                    <p class="text-xs text-stone-600 dark:text-stone-300 leading-relaxed">"Paratha Rolls and Loaded Fries are 10/10. Ordering directly from the website is super smooth."</p>
                    <div class="flex items-center justify-between pt-2 border-t border-stone-100 dark:border-stone-800">
                        <div>
                            <p class="text-xs font-extrabold">Bilal Ahmad</p>
                            <p class="text-[11px] text-stone-400">Topanwala</p>
                        </div>
                        <span class="text-yellow-400 text-xs">★★★★★</span>
                    </div>
                </div>
            </div>
        </div>
    </section>

    <!-- BurgerLandingPage Golden-Yellow Contact / Order CTA -->
    <section id="contact" class="bg-yellow-400 text-charcoal-950 py-8">
        <div class="max-w-7xl mx-auto px-4 flex flex-col md:flex-row items-center justify-between gap-4">
            <div>
                <h2 class="font-display text-2xl font-extrabold uppercase">Hungry? Order Fresh Now!</h2>
                <p class="text-xs font-bold text-charcoal-900/80 mt-0.5">Call 0332-7247289 or order online for instant kitchen dispatch.</p>
            </div>
            <div class="flex items-center gap-3">
                <a href="#menu-section" class="px-5 py-2.5 rounded-xl bg-charcoal-950 text-yellow-400 font-black text-xs shadow-lg">Order Online</a>
                <a href="tel:03327247289" class="px-5 py-2.5 rounded-xl bg-red-600 text-white font-black text-xs shadow-lg">📞 Call Kitchen</a>
            </div>
        </div>
    </section>

    <!-- Footer -->
    <footer class="mt-14 border-t border-stone-200 dark:border-stone-800 bg-white dark:bg-charcoal-900 pt-8 pb-24 sm:pb-8 text-center text-xs text-stone-500 dark:text-stone-400">
        <p class="font-display font-extrabold text-sm text-stone-800 dark:text-stone-200">CHERRY PERI FAST FOOD</p>
        <p class="mt-1">Opposite Stylo Shopping Center, Circular Road, Dera Ismail Khan</p>
        <p class="mt-1">📞 0332-7247289 • 0341-5531083 • Freshly Prepared & Delivered</p>
    </footer>

    <!-- Floating Mobile Cart Bar -->
    <div id="mobile-cart-bar" class="fixed bottom-4 inset-x-4 z-30 hidden sm:hidden">
        <button type="button" onclick="openCartDrawer()"
                class="w-full flex items-center justify-between px-4 py-3.5 rounded-2xl bg-gradient-to-r from-ember-600 to-ember-700 text-white font-bold shadow-2xl">
            <span class="flex items-center gap-2"><span>🛒</span><span id="mobile-bar-count">0 items</span></span>
            <span id="mobile-bar-total" class="font-black">Rs. 0 →</span>
        </button>
    </div>

    <!-- Live Location Prompt Modal (Bottom-sheet on mobile) -->
    <div id="location-modal-backdrop" class="fixed inset-0 z-50 hidden items-end sm:items-center justify-center bg-black/70 backdrop-blur-sm sm:p-4">
        <div class="bg-white dark:bg-charcoal-900 border-t sm:border border-stone-200 dark:border-stone-700 rounded-t-3xl sm:rounded-3xl shadow-2xl w-full max-w-sm p-6 pb-8 sm:pb-6 text-center space-y-4">
            <div class="w-14 h-14 mx-auto rounded-2xl bg-emerald-500/15 text-emerald-500 flex items-center justify-center text-3xl">📍</div>
            <div>
                <h3 class="font-display text-lg font-extrabold">Pin Your Live Location?</h3>
                <p class="text-xs text-stone-500 dark:text-stone-400 mt-1.5 leading-relaxed">
                    Allow GPS access so our rider & kitchen receive your exact Google Maps link for fast delivery.
                </p>
            </div>
            <p id="loc-modal-status" class="text-xs font-semibold text-amber-500 hidden"></p>
            <div class="flex flex-col gap-2">
                <button type="button" onclick="detectLiveLocation()"
                        class="w-full py-3 rounded-2xl bg-gradient-to-r from-emerald-600 to-emerald-700 hover:from-emerald-500 hover:to-emerald-600 text-white font-extrabold text-sm shadow-lg active:scale-95 transition">
                    📍 Detect My Live Location
                </button>
                <button type="button" onclick="closeLocationModal()"
                        class="w-full py-2.5 rounded-2xl bg-stone-100 dark:bg-charcoal-800 text-stone-600 dark:text-stone-300 font-bold text-xs">
                    Skip for Now
                </button>
            </div>
        </div>
    </div>

    <!-- Variant Selection Modal (Bottom-sheet on mobile) -->
    <div id="variant-modal-backdrop" onclick="if(event.target===this) closeVariantModal()"
         class="fixed inset-0 z-50 hidden items-end sm:items-center justify-center bg-black/65 backdrop-blur-sm sm:p-4">
        <div class="bg-white dark:bg-charcoal-900 border-t sm:border border-stone-200 dark:border-stone-700 rounded-t-3xl sm:rounded-2xl shadow-2xl w-full max-w-sm sm:max-w-xs overflow-hidden pb-4 sm:pb-0">
            <div class="flex items-center gap-3 p-3.5 border-b border-stone-100 dark:border-stone-800">
                <img id="variant-modal-img" src="" alt="" class="w-12 h-12 rounded-xl object-cover shrink-0">
                <div class="min-w-0 flex-1">
                    <div class="text-[10px] font-bold uppercase tracking-wider text-ember-500">Select Option</div>
                    <h3 id="variant-modal-title" class="text-sm font-black truncate"></h3>
                </div>
                <button type="button" onclick="closeVariantModal()" class="text-stone-400 hover:text-stone-600 text-lg font-bold px-1">✕</button>
            </div>
            <div id="variant-modal-options" class="p-3.5 space-y-2"></div>
        </div>
    </div>

    <!-- Slide-Out Cart & Checkout Drawer -->
    <div id="cart-drawer-backdrop" onclick="if(event.target===this) closeCartDrawer()"
         class="fixed inset-0 z-50 hidden justify-end bg-black/65 backdrop-blur-sm">
        <div class="w-full max-w-md bg-white dark:bg-charcoal-900 h-[100dvh] flex flex-col shadow-2xl border-l border-stone-200 dark:border-stone-800">
            <div class="p-4 border-b border-stone-200 dark:border-stone-800 flex items-center justify-between">
                <h2 class="font-display text-lg font-extrabold flex items-center gap-2">🛒 Your Order</h2>
                <button type="button" onclick="closeCartDrawer()" class="p-1.5 rounded-xl bg-stone-100 dark:bg-charcoal-800 text-sm font-bold">✕</button>
            </div>

            <div class="flex-1 overflow-y-auto p-4 space-y-4">
                <div id="cart-items-list" class="space-y-2.5"></div>

                <!-- Checkout Form -->
                <div id="checkout-form" class="pt-3 border-t border-stone-200 dark:border-stone-800 space-y-3">
                    <div class="grid grid-cols-2 gap-2">
                        <button type="button" id="btn-type-delivery" onclick="setOrderType('delivery')"
                                class="py-2.5 rounded-xl text-xs font-extrabold border-2 border-ember-600 bg-ember-600/10 text-ember-600 dark:text-ember-500">
                            🛵 Delivery
                        </button>
                        <button type="button" id="btn-type-takeaway" onclick="setOrderType('takeaway')"
                                class="py-2.5 rounded-xl text-xs font-extrabold border border-stone-200 dark:border-stone-700 text-stone-600 dark:text-stone-300">
                            🛍️ Takeaway
                        </button>
                    </div>

                    <input id="cust-name" type="text" placeholder="Your Full Name *"
                           class="w-full bg-stone-100 dark:bg-charcoal-950 border border-stone-200 dark:border-stone-800 rounded-xl px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ember-500/40">
                    <input id="cust-phone" type="tel" placeholder="WhatsApp / Phone (e.g. 0332-1234567) *"
                           class="w-full bg-stone-100 dark:bg-charcoal-950 border border-stone-200 dark:border-stone-800 rounded-xl px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ember-500/40">

                    <div id="address-block" class="space-y-2">
                        <div class="flex items-center justify-between text-xs">
                            <span class="font-bold text-stone-600 dark:text-stone-300">Delivery Address</span>
                            <button type="button" onclick="detectLiveLocation()" class="text-emerald-600 dark:text-emerald-400 font-bold hover:underline">
                                📍 Use Live GPS
                            </button>
                        </div>
                        <div id="checkout-loc-pill" class="hidden text-[11px] px-3 py-1.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-600 dark:text-emerald-400 font-semibold"></div>
                        <input id="cust-address" type="text" placeholder="House / Street / Mohalla (e.g. Muryali Mod) *"
                               class="w-full bg-stone-100 dark:bg-charcoal-950 border border-stone-200 dark:border-stone-800 rounded-xl px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ember-500/40">
                    </div>

                    <input id="cust-notes" type="text" placeholder="Special Notes (e.g. extra spicy, kam sauce)"
                           class="w-full bg-stone-100 dark:bg-charcoal-950 border border-stone-200 dark:border-stone-800 rounded-xl px-3.5 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-ember-500/40">
                </div>

                <!-- Order Success Box -->
                <div id="order-success-box" class="hidden rounded-2xl bg-emerald-500/10 border border-emerald-500/30 p-4 space-y-3">
                    <div class="text-emerald-600 dark:text-emerald-400 font-black text-base">✅ Order Confirmed!</div>
                    <p class="text-xs text-stone-600 dark:text-stone-300">Your order has been sent to our kitchen & WhatsApp!</p>
                    <pre id="order-receipt-pre" class="text-[11px] whitespace-pre-wrap font-sans bg-white dark:bg-charcoal-950 p-3 rounded-xl border border-stone-200 dark:border-stone-800"></pre>
                    <a href="https://wa.me/923327247289" target="_blank"
                       class="w-full inline-flex items-center justify-center gap-2 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs transition">
                        💬 Chat on WhatsApp (0332-7247289)
                    </a>
                </div>
            </div>

            <div class="p-4 border-t border-stone-200 dark:border-stone-800 space-y-3 bg-stone-50 dark:bg-charcoal-950">
                <div class="flex items-center justify-between text-sm font-black">
                    <span>Total (Free Delivery)</span>
                    <span id="cart-total-display" class="text-lg text-emerald-600 dark:text-emerald-400">Rs. 0</span>
                </div>
                <button id="place-order-btn" type="button" onclick="placeWebOrder()"
                        class="w-full py-3.5 rounded-2xl bg-gradient-to-r from-ember-600 to-ember-700 hover:from-ember-500 hover:to-ember-600 text-white font-black text-sm shadow-lg active:scale-95 transition">
                    🚀 Place Order Now
                </button>
            </div>
        </div>
    </div>

    <!-- Toast Notification -->
    <div id="store-toast" class="fixed top-20 right-4 z-50 hidden items-center gap-2 px-4 py-2.5 rounded-2xl bg-stone-900 dark:bg-white text-white dark:text-stone-900 text-xs font-extrabold shadow-2xl border border-stone-700 dark:border-stone-200">
        <span class="text-emerald-400 dark:text-emerald-600">✓</span>
        <span id="store-toast-text">Added to cart</span>
    </div>

    <script>
        let allItems = [];
        let cart = [];
        try { cart = JSON.parse(localStorage.getItem('cherry_peri_web_cart') || '[]'); } catch (e) { cart = []; }
        let currentCategory = 'all';
        let currentSearch = '';
        let orderType = 'delivery';
        let detectedLocationUrl = '';
        let _toastTimer = null;

        function showToast(msg) {
            const el = document.getElementById('store-toast');
            const txt = document.getElementById('store-toast-text');
            if (!el || !txt) return;
            txt.innerText = msg;
            el.classList.remove('hidden');
            el.classList.add('flex');
            clearTimeout(_toastTimer);
            _toastTimer = setTimeout(() => {
                el.classList.add('hidden');
                el.classList.remove('flex');
            }, 1800);
        }

        function toggleTheme() {
            document.documentElement.classList.toggle('dark');
        }

        function isMobileDevice() {
            return /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(navigator.userAgent || '');
        }

        function openLocationModal() {
            const m = document.getElementById('location-modal-backdrop');
            if (!isMobileDevice()) {
                setLocStatus('On laptop/PC, live location cannot be detected. Please type your location/address manually.', true);
            }
            m.classList.remove('hidden');
            m.classList.add('flex');
        }

        function closeLocationModal() {
            const m = document.getElementById('location-modal-backdrop');
            m.classList.add('hidden');
            m.classList.remove('flex');
            sessionStorage.setItem('loc_prompted', '1');
        }

        function setLocStatus(msg, isError) {
            const statusEl = document.getElementById('loc-modal-status');
            if (statusEl) {
                statusEl.innerText = msg;
                statusEl.className = `text-xs font-semibold ${isError ? 'text-rose-500' : 'text-amber-500'}`;
                statusEl.classList.remove('hidden');
            }
            const pill = document.getElementById('checkout-loc-pill');
            if (pill && msg) {
                pill.innerText = msg;
                pill.classList.remove('hidden');
            }
        }

        let _geoWatchId = null;

        function startLiveLocationWatch() {
            if (!navigator.geolocation || _geoWatchId !== null) return;
            try {
                _geoWatchId = navigator.geolocation.watchPosition(
                    onGeoSuccess,
                    () => {},
                    { enableHighAccuracy: true, maximumAge: 0, timeout: 15000 }
                );
            } catch (e) {}
        }

        function onGeoSuccess(pos) {
            const lat = pos.coords.latitude.toFixed(6);
            const lng = pos.coords.longitude.toFixed(6);
            detectedLocationUrl = `https://maps.google.com/?q=${lat},${lng}`;
            try { localStorage.setItem('cherry_peri_gps', detectedLocationUrl); } catch (e) {}
            document.getElementById('loc-badge-icon').innerText = '✅';
            document.getElementById('loc-badge-text').innerText = 'Live GPS';
            const pill = document.getElementById('checkout-loc-pill');
            pill.innerHTML = `📍 Live GPS tracking: <a href="${detectedLocationUrl}" target="_blank" class="underline">${lat}, ${lng}</a>`;
            pill.classList.remove('hidden');
            closeLocationModal();
            startLiveLocationWatch();
        }

        function detectLiveLocation() {
            if (!isMobileDevice()) {
                detectedLocationUrl = '';
                setLocStatus('On laptop/PC, live location cannot be detected. Please type your location/address manually.', true);
                return;
            }
            if (!navigator.geolocation) {
                setLocStatus('GPS not supported on this browser.', true);
                return;
            }
            setLocStatus('Detecting your GPS location...', false);
            navigator.geolocation.getCurrentPosition(
                onGeoSuccess,
                (err) => {
                    if (err && err.code === 1) {
                        setLocStatus('Location permission denied. Please allow location in browser or enter address.', true);
                        return;
                    }
                    // Fallback for desktop/Wi-Fi browsers where highAccuracy times out
                    navigator.geolocation.getCurrentPosition(
                        onGeoSuccess,
                        (err2) => {
                            const msg = (err2 && err2.code === 1)
                                ? 'Location permission denied. Enter address manually.'
                                : 'Could not detect GPS automatically. Please enter your address manually.';
                            setLocStatus(msg, true);
                        },
                        { enableHighAccuracy: false, timeout: 10000, maximumAge: 120000 }
                    );
                },
                { enableHighAccuracy: true, timeout: 7000, maximumAge: 30000 }
            );
        }

        async function loadMenu() {
            const res = await fetch('/api/menu');
            const data = await res.json();
            allItems = data.items || [];
            renderPopularStrip();
            renderGrid();
        }

        function renderPopularStrip() {
            const strip = document.getElementById('popular-strip');
            if (!strip) return;
            const popIds = ['deal_1', 'b_zinger', 'pz_sp_med', 'pr_chicken', 'fr_loaded', 'sh_chicken_platter'];
            const pops = popIds.map(id => allItems.find(i => i.id === id)).filter(Boolean);
            strip.innerHTML = '';
            pops.forEach(item => {
                const hasVar = item.prices && Object.keys(item.prices).length > 0;
                const el = document.createElement('button');
                el.type = 'button';
                el.className = "shrink-0 w-44 sm:w-48 text-left bg-white dark:bg-charcoal-900 border border-stone-200 dark:border-stone-800 hover:border-ember-500/60 rounded-2xl overflow-hidden shadow-sm hover:shadow-md transition active:scale-95";
                el.onclick = () => {
                    if (item.category === 'pizza_regular' || item.category === 'pizza_special') openPizzaModal(item);
                    else if (hasVar) openVariantModal(item);
                    else addToCart(item.id, item.name, item.price);
                };
                el.innerHTML = `
                    <img src="${item.image}" alt="${item.name}" class="h-24 w-full object-cover">
                    <div class="p-2.5">
                        <div class="text-xs font-extrabold truncate">${item.name.split('(')[0].trim()}</div>
                        <div class="text-[11px] font-black text-emerald-600 dark:text-emerald-400 mt-0.5">Rs. ${item.price}</div>
                    </div>
                `;
                strip.appendChild(el);
            });
        }

        function selectCategory(cat, btn) {
            currentCategory = cat;
            document.querySelectorAll('#store-cat-pills .cat-pill').forEach(b => b.classList.remove('active'));
            if (btn) btn.classList.add('active');
            renderGrid();
        }

        function syncMobileSearch(val) {
            document.getElementById('store-search').value = val;
            filterStoreItems();
        }

        function filterStoreItems() {
            currentSearch = (document.getElementById('store-search').value || '').toLowerCase().trim();
            renderGrid();
        }

        function renderGrid() {
            const grid = document.getElementById('store-menu-grid');
            let list = allItems;
            if (currentCategory !== 'all') list = list.filter(i => i.category === currentCategory);
            if (currentSearch) list = list.filter(i => i.name.toLowerCase().includes(currentSearch));

            if (!list.length) {
                grid.innerHTML = `<div class="col-span-full py-16 text-center text-stone-400 text-sm">No items found.</div>`;
                return;
            }

            grid.innerHTML = '';
            list.forEach(item => {
                const hasVar = item.prices && Object.keys(item.prices).length > 0;
                let title = item.name, desc = '';
                if (item.name.includes('(') && item.name.includes(')')) {
                    const a = item.name.indexOf('('), b = item.name.lastIndexOf(')');
                    title = item.name.substring(0, a).trim();
                    desc = item.name.substring(a + 1, b).trim();
                }
                let priceText = `Rs. ${item.price}`;
                if (hasVar) {
                    const vals = Object.values(item.prices);
                    const mn = Math.min(...vals), mx = Math.max(...vals);
                    priceText = mn === mx ? `Rs. ${mn}` : `Rs. ${mn}–${mx}`;
                }
                const inCartQty = cart
                    .filter(c => c.id === item.id || c.id.startsWith(item.id + '_'))
                    .reduce((s, c) => s + c.qty, 0);

                const card = document.createElement('button');
                card.type = 'button';
                card.className = "w-full text-left bg-white dark:bg-charcoal-900 border border-stone-200/90 dark:border-stone-800 hover:border-ember-500/60 rounded-2xl overflow-hidden shadow-sm hover:shadow-xl transition-all flex flex-col justify-between cursor-pointer group active:scale-[0.98]";
                card.onclick = () => {
                    if (item.category === 'pizza_regular' || item.category === 'pizza_special') openPizzaModal(item);
                    else if (hasVar) openVariantModal(item);
                    else addToCart(item.id, item.name, item.price);
                };
                card.innerHTML = `
                    <div class="w-full">
                        <div class="relative h-32 sm:h-36 bg-stone-100 dark:bg-charcoal-950 group-hover:bg-yellow-400 transition-colors duration-300 p-2 overflow-hidden rounded-t-2xl">
                            <img src="${item.image}" alt="${title}" loading="lazy" class="w-full h-full object-cover rounded-xl group-hover:scale-110 transition-transform duration-300">
                            <div class="absolute inset-x-0 bottom-0 h-8 bg-gradient-to-t from-black/60 to-transparent pointer-events-none"></div>
                            ${inCartQty > 0 ? `<span class="absolute top-2 left-2 px-2 py-0.5 rounded-lg text-[10px] font-black bg-emerald-500 text-charcoal-950 shadow">${inCartQty}x</span>` : ''}
                            ${hasVar ? `<span class="absolute top-2 right-2 px-2 py-0.5 rounded-lg text-[10px] font-extrabold bg-amber-400 text-charcoal-950 shadow">Options</span>` : ''}
                        </div>
                        <div class="p-3">
                            <h3 class="text-xs sm:text-sm font-extrabold leading-snug line-clamp-1 group-hover:text-ember-600 dark:group-hover:text-amber-400 transition-colors">${title}</h3>
                            <p class="text-[11px] text-stone-500 dark:text-stone-400 mt-0.5 line-clamp-2 min-h-[28px]">${desc || (item.category_name || '').split('(')[0].trim()}</p>
                        </div>
                    </div>
                    <div class="w-full px-3 pb-3 pt-2 border-t border-stone-100 dark:border-stone-800 flex items-center justify-between">
                        <span class="text-sm font-black text-emerald-600 dark:text-emerald-400">${priceText}</span>
                        <span class="px-2.5 py-1 rounded-xl bg-yellow-400 text-charcoal-950 text-[11px] font-black group-hover:bg-yellow-300 transition">${hasVar ? 'Choose' : '+ Add'}</span>
                    </div>
                `;
                grid.appendChild(card);
            });
        }

        function openPizzaModal(item) {
            const modal = document.getElementById('variant-modal-backdrop');
            document.getElementById('variant-modal-img').src = item.image;
            document.getElementById('variant-modal-title').innerText = `${item.name} — Rs. ${item.price}`;
            const opts = document.getElementById('variant-modal-options');
            opts.innerHTML = '';

            const flavors = item.category === 'pizza_special'
                ? ['Cherry Peri Special', 'Malai Boti', 'Bihari Kabab']
                : ['Tikka', 'Fajita', 'Tandoori', 'Hot N Spicy', 'BBQ', 'Cheese Lover'];
            const crusts = ['Regular Pan', 'Peri Crown', 'Cheese Stuffer', 'Kabab Stuffer'];

            let selectedFlavor = flavors[0];
            let selectedCrust = crusts[0];

            const flLabel = document.createElement('div');
            flLabel.className = 'text-[11px] font-extrabold uppercase tracking-wider text-stone-400';
            flLabel.innerText = '1. Choose Flavor';
            opts.appendChild(flLabel);

            const flGrid = document.createElement('div');
            flGrid.className = 'grid grid-cols-2 gap-1.5';
            flavors.forEach((fl, idx) => {
                const b = document.createElement('button');
                b.type = 'button';
                b.className = `px-2.5 py-2 rounded-xl text-xs font-bold border transition ${idx === 0 ? 'border-ember-600 bg-ember-600/15 text-ember-500' : 'border-stone-200 dark:border-stone-700 bg-stone-100 dark:bg-charcoal-800'}`;
                b.innerText = fl;
                b.onclick = () => {
                    selectedFlavor = fl;
                    flGrid.querySelectorAll('button').forEach(x => x.className = 'px-2.5 py-2 rounded-xl text-xs font-bold border transition border-stone-200 dark:border-stone-700 bg-stone-100 dark:bg-charcoal-800');
                    b.className = 'px-2.5 py-2 rounded-xl text-xs font-bold border transition border-ember-600 bg-ember-600/15 text-ember-500';
                };
                flGrid.appendChild(b);
            });
            opts.appendChild(flGrid);

            const crLabel = document.createElement('div');
            crLabel.className = 'text-[11px] font-extrabold uppercase tracking-wider text-stone-400 pt-2';
            crLabel.innerText = '2. Choose Crust';
            opts.appendChild(crLabel);

            const crGrid = document.createElement('div');
            crGrid.className = 'grid grid-cols-2 gap-1.5';
            crusts.forEach((cr, idx) => {
                const b = document.createElement('button');
                b.type = 'button';
                b.className = `px-2.5 py-2 rounded-xl text-xs font-bold border transition ${idx === 0 ? 'border-amber-500 bg-amber-500/15 text-amber-500' : 'border-stone-200 dark:border-stone-700 bg-stone-100 dark:bg-charcoal-800'}`;
                b.innerText = cr;
                b.onclick = () => {
                    selectedCrust = cr;
                    crGrid.querySelectorAll('button').forEach(x => x.className = 'px-2.5 py-2 rounded-xl text-xs font-bold border transition border-stone-200 dark:border-stone-700 bg-stone-100 dark:bg-charcoal-800');
                    b.className = 'px-2.5 py-2 rounded-xl text-xs font-bold border transition border-amber-500 bg-amber-500/15 text-amber-500';
                };
                crGrid.appendChild(b);
            });
            opts.appendChild(crGrid);

            const addBtn = document.createElement('button');
            addBtn.type = 'button';
            addBtn.className = 'w-full mt-3 py-3 rounded-xl bg-gradient-to-r from-ember-600 to-ember-700 text-white font-black text-sm shadow-lg active:scale-95 transition';
            addBtn.innerText = `Add to Order — Rs. ${item.price}`;
            addBtn.onclick = () => {
                const key = `${item.id}_${selectedFlavor.toLowerCase().replace(/\s+/g, '_')}_${selectedCrust.toLowerCase().replace(/\s+/g, '_')}`;
                addToCart(key, `${item.name} — ${selectedFlavor} (${selectedCrust})`, item.price);
                closeVariantModal();
            };
            opts.appendChild(addBtn);

            modal.classList.remove('hidden');
            modal.classList.add('flex');
        }

        function openVariantModal(item) {
            const modal = document.getElementById('variant-modal-backdrop');
            document.getElementById('variant-modal-img').src = item.image;
            document.getElementById('variant-modal-title').innerText = item.name;
            const opts = document.getElementById('variant-modal-options');
            opts.innerHTML = '';
            Object.entries(item.prices).forEach(([k, p]) => {
                const label = k.charAt(0).toUpperCase() + k.slice(1);
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = "w-full flex items-center justify-between px-4 py-3 rounded-xl bg-stone-100 dark:bg-charcoal-800 hover:bg-ember-600 hover:text-white font-bold text-sm transition";
                btn.innerHTML = `<span>${label}</span><span class="font-black">Rs. ${p}</span>`;
                btn.onclick = () => {
                    addToCart(`${item.id}_${k}`, `${item.name} (${label})`, p);
                    closeVariantModal();
                };
                opts.appendChild(btn);
            });
            modal.classList.remove('hidden');
            modal.classList.add('flex');
        }

        function closeVariantModal() {
            const m = document.getElementById('variant-modal-backdrop');
            m.classList.add('hidden');
            m.classList.remove('flex');
        }

        function addToCart(id, name, price) {
            const ex = cart.find(i => i.id === id);
            if (ex) ex.qty += 1;
            else cart.push({ id, name, price, qty: 1 });
            try { localStorage.setItem('cherry_peri_web_cart', JSON.stringify(cart)); } catch (e) {}
            showToast(`Added ${name.split('(')[0].trim()}`);
            renderCart();
            renderGrid();
        }

        function updateQty(id, delta) {
            const ex = cart.find(i => i.id === id);
            if (!ex) return;
            ex.qty += delta;
            if (ex.qty <= 0) cart = cart.filter(i => i.id !== id);
            try { localStorage.setItem('cherry_peri_web_cart', JSON.stringify(cart)); } catch (e) {}
            renderCart();
            renderGrid();
        }

        function renderCart() {
            const count = cart.reduce((s, i) => s + i.qty, 0);
            const total = cart.reduce((s, i) => s + i.price * i.qty, 0);
            document.getElementById('nav-cart-count').innerText = count;
            document.getElementById('cart-total-display').innerText = `Rs. ${total.toLocaleString()}`;
            document.getElementById('mobile-bar-count').innerText = `${count} item${count === 1 ? '' : 's'}`;
            document.getElementById('mobile-bar-total').innerText = `Rs. ${total.toLocaleString()} →`;
            const bar = document.getElementById('mobile-cart-bar');
            if (count > 0) bar.classList.remove('hidden');
            else bar.classList.add('hidden');

            const listEl = document.getElementById('cart-items-list');
            if (!cart.length) {
                listEl.innerHTML = `<div class="py-10 text-center text-stone-400 text-xs">Your cart is empty. Add items from the menu!</div>`;
                return;
            }
            listEl.innerHTML = '';
            cart.forEach(it => {
                const row = document.createElement('div');
                row.className = "flex items-center justify-between gap-2 p-2.5 rounded-xl bg-stone-100 dark:bg-charcoal-950 text-xs";
                row.innerHTML = `
                    <div class="min-w-0 flex-1">
                        <div class="font-bold truncate">${it.name}</div>
                        <div class="text-emerald-600 dark:text-emerald-400 font-bold">Rs. ${it.price * it.qty}</div>
                    </div>
                    <div class="flex items-center gap-1.5">
                        <button onclick="updateQty('${it.id}', -1)" class="w-6 h-6 rounded-lg bg-white dark:bg-charcoal-800 font-bold">-</button>
                        <span class="w-4 text-center font-bold">${it.qty}</span>
                        <button onclick="updateQty('${it.id}', 1)" class="w-6 h-6 rounded-lg bg-white dark:bg-charcoal-800 font-bold">+</button>
                    </div>
                `;
                listEl.appendChild(row);
            });
        }

        function setOrderType(t) {
            orderType = t;
            const dBtn = document.getElementById('btn-type-delivery');
            const tBtn = document.getElementById('btn-type-takeaway');
            const addrBlock = document.getElementById('address-block');
            if (t === 'delivery') {
                dBtn.className = "py-2.5 rounded-xl text-xs font-extrabold border-2 border-ember-600 bg-ember-600/10 text-ember-600 dark:text-ember-500";
                tBtn.className = "py-2.5 rounded-xl text-xs font-extrabold border border-stone-200 dark:border-stone-700 text-stone-600 dark:text-stone-300";
                addrBlock.classList.remove('hidden');
            } else {
                tBtn.className = "py-2.5 rounded-xl text-xs font-extrabold border-2 border-ember-600 bg-ember-600/10 text-ember-600 dark:text-ember-500";
                dBtn.className = "py-2.5 rounded-xl text-xs font-extrabold border border-stone-200 dark:border-stone-700 text-stone-600 dark:text-stone-300";
                addrBlock.classList.add('hidden');
            }
        }

        function openCartDrawer() {
            document.getElementById('order-success-box').classList.add('hidden');
            document.getElementById('checkout-form').classList.remove('hidden');
            document.getElementById('place-order-btn').classList.remove('hidden');
            const d = document.getElementById('cart-drawer-backdrop');
            d.classList.remove('hidden');
            d.classList.add('flex');
        }

        function closeCartDrawer() {
            const d = document.getElementById('cart-drawer-backdrop');
            d.classList.add('hidden');
            d.classList.remove('flex');
        }

        async function placeWebOrder() {
            if (!cart.length) return alert('Please add at least one item to your cart.');
            const name = document.getElementById('cust-name').value.trim();
            const phone = document.getElementById('cust-phone').value.trim();
            const address = document.getElementById('cust-address').value.trim();
            const notes = document.getElementById('cust-notes').value.trim();

            if (!name || !phone) return alert('Please enter your Name and Phone number.');
            if (orderType === 'delivery' && !address && !detectedLocationUrl) {
                return alert('Please enter your Delivery Address or enable Live GPS Location.');
            }

            const btn = document.getElementById('place-order-btn');
            btn.disabled = true;
            btn.innerText = 'Placing Order...';
            try {
                const res = await fetch('/api/web/order', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        customer_name: name,
                        customer_phone: phone,
                        order_type: orderType,
                        address: orderType === 'takeaway' ? 'Takeaway / Self-Pickup (Counter)' : (address || 'Live GPS Location'),
                        location_url: isMobileDevice() ? detectedLocationUrl : '',
                        special_notes: notes,
                        items: cart
                    })
                });
                const data = await res.json();
                if (!res.ok) throw new Error(data.detail || 'Order failed');
                cart = [];
                try { localStorage.removeItem('cherry_peri_web_cart'); } catch (e) {}
                renderCart();
                renderGrid();
                document.getElementById('checkout-form').classList.add('hidden');
                document.getElementById('place-order-btn').classList.add('hidden');
                document.getElementById('order-receipt-pre').innerText = data.slip || `Order ${data.order_id} confirmed!`;
                document.getElementById('order-success-box').classList.remove('hidden');
            } catch (e) {
                alert('Error placing order: ' + e.message);
            } finally {
                btn.disabled = false;
                btn.innerText = '🚀 Place Order Now';
            }
        }

        loadMenu();
        renderCart();
        if (isMobileDevice() && !sessionStorage.getItem('loc_prompted')) {
            setTimeout(openLocationModal, 600);
        }
        if (typeof ScrollReveal !== 'undefined') {
            const sr = ScrollReveal({ origin: 'top', distance: '40px', duration: 1200, delay: 150 });
            sr.reveal('.sr-card', { interval: 120 });
            sr.reveal('.sr-promo', { origin: 'left', interval: 150 });
            sr.reveal('.sr-about-img', { origin: 'bottom' });
            sr.reveal('.sr-about-text', { origin: 'top' });
            sr.reveal('.sr-review', { interval: 120 });
        }
        if (typeof gsap !== 'undefined') {
            gsap.from('header', { y: -12, opacity: 0, duration: 0.45, ease: 'power2.out' });
            gsap.from('#hero-3d-grid > div', { scale: 0.92, opacity: 0, y: 20, stagger: 0.1, duration: 0.65, ease: 'power3.out' });
        }
        const heroGrid = document.getElementById('hero-3d-grid');
        if (heroGrid && window.matchMedia('(pointer: fine)').matches) {
            heroGrid.addEventListener('mousemove', (e) => {
                const r = heroGrid.getBoundingClientRect();
                const x = ((e.clientX - r.left) / r.width - 0.5) * 10;
                const y = ((e.clientY - r.top) / r.height - 0.5) * -10;
                heroGrid.style.transform = `perspective(1000px) rotateX(${y}deg) rotateY(${x}deg)`;
            });
            heroGrid.addEventListener('mouseleave', () => {
                heroGrid.style.transform = 'perspective(1000px) rotateX(0deg) rotateY(0deg)';
            });
        }
    </script>
</body>
</html>"""
