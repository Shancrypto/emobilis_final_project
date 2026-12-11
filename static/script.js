"use strict";

/* ============================================================
   SMART AGRIC - FRONTEND JAVASCRIPT
============================================================ */


/* ============================================================
   API HELPER & SESSION MANAGEMENT
============================================================ */

function getCookie(name) {
    const match = document.cookie.match(new RegExp('(^|;\\s*)' + name + '=([^;]*)'));
    return match ? decodeURIComponent(match[2]) : null;
}


async function apiFetch(url, options = {}) {
    const token =
        localStorage.getItem('access_token') ||
        sessionStorage.getItem('access_token');

    options.headers = options.headers || {};

    // Session cookie (Django login) is only honoured together with CSRF;
    // send the token Django sets on the cookie for unsafe methods.
    const method = (options.method || 'GET').toUpperCase();
    if (!['GET', 'HEAD', 'OPTIONS', 'TRACE'].includes(method)) {
        const csrf = getCookie('csrftoken');
        if (csrf && !options.headers['X-CSRFToken']) {
            options.headers['X-CSRFToken'] = csrf;
        }
    }
    options.credentials = options.credentials || 'same-origin';

    if (token) {
        options.headers['Authorization'] = `Bearer ${token}`;
    }

    if (!(options.body instanceof FormData) &&
        !options.headers['Content-Type']) {
        options.headers['Content-Type'] = 'application/json';
    }

    try {
        const res = await fetch(url, options);

        if (res.status === 401 && token && !url.includes('/api/auth/login/')) {
            // Token expired / invalid: end the session instead of showing stale data.
            logout();
            showToast('Session expired. Please log in again.');
            throw new Error('Unauthorized');
        }

        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));

            let errMsg = errData.detail;

            if (!errMsg) {
                const fieldErrors = Object.entries(errData)
                    .map(([field, msgs]) => {
                        const text = Array.isArray(msgs)
                            ? msgs.join(' ')
                            : String(msgs);

                        return `${field}: ${text}`;
                    })
                    .join(' ');

                errMsg = fieldErrors || 'Request failed';
            }

            throw new Error(errMsg);
        }

        if (res.status === 204) return null;

        return await res.json();

    } catch (error) {
        console.error('API Error:', error);
        throw error;
    }
}


function getSession() {
    const token =
        localStorage.getItem('access_token') ||
        sessionStorage.getItem('access_token');

    const userRaw =
        localStorage.getItem('session_user') ||
        sessionStorage.getItem('session_user');

    if (token && userRaw) {
        return JSON.parse(userRaw);
    }

    return null;
}


function setSession(tokenData, remember) {
    const storage = remember ? localStorage : sessionStorage;

    storage.setItem(
        'access_token',
        tokenData.access || tokenData.token || ''
    );

    storage.setItem(
        'refresh_token',
        tokenData.refresh || ''
    );

    storage.setItem(
        'session_user',
        JSON.stringify(tokenData.user || {})
    );
}


function clearSession() {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('session_user');

    sessionStorage.removeItem('access_token');
    sessionStorage.removeItem('refresh_token');
    sessionStorage.removeItem('session_user');
}


/* ============================================================
   AUTHENTICATION - LOGIN AND REGISTRATION
============================================================ */


/* FIXED ROLE SELECTION */

function pickRole(role) {
    selectRoleAndShowForm(role);
}


/* SHOW REGISTRATION ROLE OPTIONS */

function showRoleSelection() {
    const loginPanel = document.getElementById('loginPanel');
    const rolePanel = document.getElementById('roleSelectionPanel');
    const signupPanel = document.getElementById('signupPanel');

    if (!loginPanel || !rolePanel || !signupPanel) {
        console.error('Registration panels could not be found.');
        return;
    }

    loginPanel.style.display = 'none';
    rolePanel.style.display = 'block';
    signupPanel.style.display = 'none';

    scrollToAuthCards();
}


/* SHOW LOGIN FORM */

function showLoginOnly() {
    const loginPanel = document.getElementById('loginPanel');
    const rolePanel = document.getElementById('roleSelectionPanel');
    const signupPanel = document.getElementById('signupPanel');

    if (!loginPanel || !rolePanel || !signupPanel) {
        console.error('Login panels could not be found.');
        return;
    }

    loginPanel.style.display = 'block';
    rolePanel.style.display = 'none';
    signupPanel.style.display = 'none';

    scrollToAuthCards();
}


/* SELECT USER ROLE AND DISPLAY CORRECT FORM */

function selectRoleAndShowForm(role) {

    const signupRole = document.getElementById('signupRole');

    const farmerFields = document.getElementById('farmerFields');
    const buyerFields = document.getElementById('buyerFields');
    const driverFields = document.getElementById('driverFields');

    const signupTitle = document.getElementById('signupTitle');
    const signupHint = document.getElementById('signupHint');

    const rolePanel = document.getElementById('roleSelectionPanel');
    const signupPanel = document.getElementById('signupPanel');

    if (
        !signupRole ||
        !farmerFields ||
        !buyerFields ||
        !driverFields ||
        !signupTitle ||
        !signupHint ||
        !rolePanel ||
        !signupPanel
    ) {
        console.error('One or more registration elements are missing.');
        return;
    }

    signupRole.value = role;

    // Hide all role-specific fields first
    farmerFields.style.display = 'none';
    buyerFields.style.display = 'none';
    driverFields.style.display = 'none';


    // FARMER REGISTRATION

    if (role === 'farmer') {

        farmerFields.style.display = 'grid';

        signupTitle.textContent =
            '🧑‍🌾 Register as Farmer/Seller';

        signupHint.textContent =
            'Complete your farmer registration with verification documents.';
    }


    // BUYER REGISTRATION

    else if (role === 'buyer') {

        buyerFields.style.display = 'grid';

        signupTitle.textContent =
            '🛒 Register as Buyer';

        signupHint.textContent =
            'Complete your buyer registration.';
    }


    // DRIVER REGISTRATION

    else if (role === 'driver') {

        driverFields.style.display = 'grid';

        signupTitle.textContent =
            '🚚 Register as Driver';

        signupHint.textContent =
            'Complete your driver registration with verification documents.';
    }

    else {
        console.error('Invalid registration role:', role);
        return;
    }


    // Hide role selection and show registration form

    rolePanel.style.display = 'none';
    signupPanel.style.display = 'block';

    scrollToAuthCards();
}


/* FIXED NAVIGATION SHORTCUT */

function scrollToAuth(which) {

    if (which === 'signup' || which === 'register') {
        showRoleSelection();
    }

    else {
        showLoginOnly();
    }
}


/* Scroll the landing page to the auth panels.
   The panels are hidden/shown on the line before this runs, so the browser
   needs a frame to lay them out before the target has a real position. */
function scrollToAuthCards() {

    const target = document.getElementById('authCards');

    if (!target) return;

    // Only meaningful on the public landing page.
    const authScreen = document.getElementById('authScreen');

    if (authScreen && getComputedStyle(authScreen).display === 'none') return;

    requestAnimationFrame(() => {
        target.scrollIntoView({
            behavior: 'smooth',
            block: 'start'
        });
    });
}


/* ============================================================
   USER REGISTRATION
============================================================ */

async function handleSignup(e) {

    e.preventDefault();

    const get = (id) => document.getElementById(id);

    const fullName =
        (get('signupName')?.value || '').trim();

    const phone =
        (get('signupPhone')?.value || '').trim();

    const country =
        (get('signupCountry')?.value || '').trim();

    const location =
        (get('signupLocation')?.value || '').trim();

    const email =
        (get('signupEmail')?.value || '').trim().toLowerCase();

    const password =
        get('signupPassword')?.value || '';

    const role =
        get('signupRole')?.value;

    const errBox =
        get('signupError');

    errBox.textContent = '';


    // Validate password

    if (password.length < 8) {
        errBox.textContent =
            'Password must be at least 8 characters.';
        return false;
    }


    // Validate role

    if (!['farmer', 'buyer', 'driver'].includes(role)) {
        errBox.textContent =
            'Please select a valid registration role.';
        return false;
    }


    // Create form data

    const formData = new FormData();

    formData.append(
        'first_name',
        fullName.split(' ')[0] || ''
    );

    formData.append(
        'last_name',
        fullName.split(' ').slice(1).join(' ') || ''
    );

    formData.append('email', email);
    formData.append('phone', phone);
    formData.append('password', password);
    formData.append('role', role);
    formData.append('country', country);
    formData.append('location', location);


    // FARMER DETAILS

    if (role === 'farmer') {

        formData.append(
            'national_id',
            document.getElementById('farmerNationalId')?.value.trim() || ''
        );

        formData.append(
            'county',
            document.getElementById('farmerCounty')?.value.trim() || ''
        );

        formData.append(
            'sub_county',
            document.getElementById('farmerSubCounty')?.value.trim() || ''
        );

        formData.append(
            'farm_name',
            document.getElementById('farmName')?.value.trim() || ''
        );

        formData.append(
            'farm_location',
            document.getElementById('farmLocation')?.value.trim() || ''
        );

        formData.append(
            'agricultural_activities',
            document.getElementById('agriculturalActivities')?.value.trim() || ''
        );

        formData.append(
            'products_intended',
            document.getElementById('productsIntended')?.value.trim() || ''
        );


        // Farmer documents

        const nationalIdDoc =
            document.getElementById('nationalIdDocument')?.files[0];

        const farmPhoto =
            document.getElementById('farmPhoto')?.files[0];

        const cooperativeMembership =
            document.getElementById('cooperativeMembership')?.files[0];

        const additionalEvidence =
            document.getElementById('additionalEvidence')?.files[0];


        if (nationalIdDoc) {
            formData.append('national_id_document', nationalIdDoc);
        }

        if (farmPhoto) {
            formData.append('farm_photo', farmPhoto);
        }

        if (cooperativeMembership) {
            formData.append('cooperative_membership', cooperativeMembership);
        }

        if (additionalEvidence) {
            formData.append('additional_evidence', additionalEvidence);
        }
    }


    // BUYER DETAILS

    else if (role === 'buyer') {

        formData.append(
            'county',
            document.getElementById('buyerCounty')?.value.trim() || ''
        );

        formData.append(
            'buyer_category',
            document.getElementById('buyerCategory')?.value || 'individual'
        );

        formData.append(
            'delivery_location',
            document.getElementById('deliveryLocation')?.value.trim() || ''
        );


        const businessRegDoc =
            document.getElementById('businessRegDocument')?.files[0];

        if (businessRegDoc) {
            formData.append(
                'business_registration_document',
                businessRegDoc
            );
        }
    }


    // DRIVER DETAILS

    else if (role === 'driver') {

        formData.append(
            'national_id',
            document.getElementById('nationalId')?.value.trim() || ''
        );

        formData.append(
            'driving_license_number',
            document.getElementById('drivingLicense')?.value.trim() || ''
        );

        formData.append(
            'driving_license_class',
            document.getElementById('drivingLicenseClass')?.value.trim() || ''
        );

        formData.append(
            'driving_license_expiry',
            document.getElementById('licenseExpiry')?.value || ''
        );

        formData.append(
            'experience_years',
            parseInt(
                document.getElementById('experienceYears')?.value || '0',
                10
            ) || 0
        );

        formData.append(
            'county',
            document.getElementById('driverCounty')?.value.trim() || ''
        );

        formData.append(
            'town',
            document.getElementById('driverTown')?.value.trim() || ''
        );

        formData.append(
            'areas_served',
            document.getElementById('areasServed')?.value.trim() || ''
        );

        formData.append(
            'emergency_contact',
            document.getElementById('emergencyContactName')?.value.trim() || ''
        );

        formData.append(
            'emergency_contact_phone',
            document.getElementById('emergencyContactPhone')?.value.trim() || ''
        );


        // Driver documents

        const driverNationalIdDoc =
            document.getElementById('driverNationalIdDoc')?.files[0];

        const drivingLicensePhoto =
            document.getElementById('drivingLicensePhoto')?.files[0];

        const vehicleLogbook =
            document.getElementById('vehicleLogbook')?.files[0];

        const insuranceDocument =
            document.getElementById('insuranceDocument')?.files[0];


        if (driverNationalIdDoc) {
            formData.append('national_id_document', driverNationalIdDoc);
        }

        if (drivingLicensePhoto) {
            formData.append('driving_license_photo', drivingLicensePhoto);
        }

        if (vehicleLogbook) {
            formData.append('vehicle_logbook', vehicleLogbook);
        }

        if (insuranceDocument) {
            formData.append('insurance_document', insuranceDocument);
        }
    }


    // SEND REGISTRATION DATA TO DJANGO

    try {

        const response = await fetch('/api/auth/signup/', {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error ||
                data.detail ||
                'Signup failed'
            );
        }


        // Login after successful registration

        const loginData = await apiFetch(
            '/api/auth/login/',
            {
                method: 'POST',
                body: JSON.stringify({
                    email: email,
                    password: password
                })
            }
        );


        setSession(loginData, true);

        enterApp(loginData.user || loginData);

        showToast(
            'Successfully registered and logged in! 🌿'
        );

    } catch (error) {

        console.error('Registration error:', error);

        errBox.textContent =
            error.message || 'Signup failed';
    }

    return false;
}


/* ============================================================
   USER LOGIN
============================================================ */

async function handleLogin(e) {

    e.preventDefault();

    const email =
        (document.getElementById('loginEmail')?.value || '').trim().toLowerCase();

    const password =
        document.getElementById('loginPassword')?.value || '';

    const rememberMe =
        !!document.getElementById('loginRememberMe')?.checked;

    const errBox =
        document.getElementById('loginError');

    errBox.textContent = '';


    try {

        // api/auth/login/ (agricapp.auth_api) returns JWT tokens + the user
        const loginData = await apiFetch(
            '/api/auth/login/',
            {
                method: 'POST',
                body: JSON.stringify({
                    email: email,
                    password: password
                })
            }
        );

        if (!loginData.access) {
            throw new Error('Login did not return an access token');
        }

        setSession(loginData, rememberMe);

        enterApp(loginData.user || loginData);

        showToast('Successfully logged in! 🔑');

    } catch (error) {

        console.error('Login error:', error);

        errBox.textContent =
            error.message || 'Login failed';
    }

    return false;
}


/* ============================================================
   LOGOUT
============================================================ */

function logout() {

    clearSession();

    appState.user = null;
    appState.summary = null;

    document.body.removeAttribute('data-role');

    document.getElementById('appRoot').style.display = 'none';

    document.getElementById('authScreen').style.display = 'block';

    document.getElementById('loginEmail').value = '';

    document.getElementById('loginPassword').value = '';

    showLoginOnly();

    showToast('Successfully logged out! 👋');

    loadWeatherAlerts();
}


/* ============================================================
   ENTER APPLICATION
============================================================ */

function enterApp(user) {

    document.getElementById('authScreen').style.display = 'none';

    document.getElementById('appRoot').style.display = 'block';


    if (user && user.role) {
        document.body.setAttribute('data-role', user.role);
    }


    const displayName =
        (user && user.username) ||
        (user && user.email) ||
        '—';
    document.getElementById('chipName').textContent = displayName;

    const avatarEl = document.getElementById('chipAvatar');
    if (avatarEl) {
        const nameStr = String(displayName).trim();
        avatarEl.textContent = nameStr && nameStr !== '—'
            ? nameStr.split(/\s+/).map(w => w[0]).slice(0, 2).join('').toUpperCase()
            : '👤';
    }


    document.getElementById('chipRole').textContent =
        user && (
            user.role === 'farmer'
                ? 'Farmer'
                : user.role === 'admin'
                    ? 'Admin'
                    : user.role === 'driver'
                        ? 'Driver'
                        : 'Buyer'
        );


    document.getElementById('homeGreeting').innerHTML =
        user && (
            user.role === 'farmer'
                ? `Welcome back, <span>${user.username || user.email}</span> 🌾`
                : user.role === 'admin'
                    ? `Welcome back, Admin <span>${user.username || user.email}</span> ⚙️`
                    : user.role === 'driver'
                        ? `Welcome back, <span>${user.username || user.email}</span> 🚚`
                        : `Welcome back, <span>${user.username || user.email}</span> 🛒`
        );


    appState.user = user || null;
    loadCartFromStorage();
    updateCartBadges();

    let initialView = user && user.role === 'admin' ? 'adminoverview' : 'home';
    const pendingRaw = sessionStorage.getItem('pending_cart_item');
    if (pendingRaw && user && user.role === 'buyer') {
        sessionStorage.removeItem('pending_cart_item');
        try {
            const pending = JSON.parse(pendingRaw);
            if (pending && pending.product) {
                addItemToCartState(pending.product, pending.quantity_kg || 1);
                initialView = 'cart';
            }
        } catch (err) {
            console.error(err);
        }
    }

    switchView(initialView);

    loadAllAppData(user);
}


/* ============================================================
   RESUME SESSION WHEN PAGE LOADS
============================================================ */

/* ============================================================
   APP BOOT
============================================================ */

document.addEventListener('DOMContentLoaded', () => {

    const session = getSession();

    if (session) {
        enterApp(session);
    } else {
        loadWeatherAlerts();
        loadPublicMarketplace();
    }
});


/* ============================================================
   TOAST NOTIFICATIONS
============================================================ */

function showToast(msg, duration) {

    const t = document.getElementById('toast');

    if (!t) return;

    t.textContent = msg;

    t.classList.add('show');

    setTimeout(() => {
        t.classList.remove('show');
    }, duration || 3000);
}


/* ============================================================
   APPLICATION STATE
============================================================ */

const appState = {
    user: null,
    summary: null,
    products: [],
    cart: [],
    adminPayFilter: '',
    adminPaymentsCache: [],
    paymentConfig: null,
    marketPrices: [],
    weather: [],
    tips: [],
    messages: [],
    favorites: [],
    salesChart: null,
    salesChart2: null
};


/* ============================================================
   SMALL RENDERING HELPERS
============================================================ */

function esc(value) {
    return String(value === null || value === undefined ? '' : value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}


function money(value) {
    return 'KSh ' + Number(value || 0).toLocaleString('en-KE', {
        maximumFractionDigits: 0
    });
}


function setText(id, value) {
    const el = document.getElementById(id);
    if (el) el.textContent = value;
}


function statusPill(status) {
    const map = {
        paid: 'good',
        approved: 'good',
        delivered: 'good',
        in_transit: 'warn',
        pending: 'warn',
        pending_admin_approval: 'warn',
        cancelled: 'bad',
        rejected: 'bad',
        active: 'good',
        low_stock: 'warn',
        sold_out: 'bad',
        removed: 'bad'
    };
    const cls = map[status] || '';
    const label = String(status || '').replace(/_/g, ' ');
    return `<span class="pill ${cls}">${esc(label)}</span>`;
}


const PRODUCT_IMAGE_MAP = [
    [/sukuma|sukuma\s*wiki|mrenda|collard/, 'sukuma.jpg'],
    [/spinach|spinash|managu|terere|amaranth|nightshade/, 'spinach.jpg'],
    [/kale/, 'kale.jpg'],
    [/cabbage|lettuce|broccoli|cauliflower/, 'cabbage.jpg'],
    [/maize|corn|mhogo|wheat|grain|paddy|rice/, 'maize.jpg'],
    [/bean|pea|green\s*gram|ndengu|mbaazi/, 'beans.jpg'],
    [/tomato/, 'tomatoes.jpg'],
    [/onion|kitunguu/, 'onions.jpg'],
    [/potato|viazi|irish/, 'potatoes.jpg'],
    [/carrot|karoti/, 'carrots.jpg'],
    [/capsicum|pepper|pilipili|ishowe/, 'capsicum.jpg'],
    [/fruit|mango|orange|banana|avocado|pawpaw|passion|watermelon|melon/, 'fruits.jpg'],
    [/vegetable|greens|mboga/, 'vegetables.jpg'],
    [/hen|chicken|poultry|duck|turkey|egg/, 'chicken.jpg'],
    [/goat|cow|dairy|milk|livestock|animal|rabbit/, '/static/images/about-field.jpg'],
];

function productThumb(product) {
    if (product.image) return product.image;
    const text = `${product.category || ''} ${product.name || ''}`.toLowerCase();
    for (const [pattern, file] of PRODUCT_IMAGE_MAP) {
        if (pattern.test(text)) {
            return file.startsWith('/') ? file : `/static/images/products/${file}`;
        }
    }
    return null; // caller renders a clean "no image" placeholder
}


function listingCard(product, actionsHtml) {
    const verified = product.farmer_verified
        ? ' <span class="pill good">Verified</span>'
        : '';
    const thumbUrl = productThumb(product);
    const thumbHtml = thumbUrl
        ? `<div class="thumb" style="background-image:url('${esc(thumbUrl)}')"></div>`
        : `<div class="thumb lib-noimg"><span>🖼️</span><em>No product image available</em></div>`;
    return `
      <div class="listing-card">
        ${thumbHtml}
        <div class="info">
          <h4>${esc(product.name)}${verified}</h4>
          <div class="price">${money(product.price_per_kg)} <small>/kg</small></div>
          <div class="by">${esc(product.farmer_name || 'Farmer')} · ${esc(product.location)} · ${esc(product.quantity_kg)}kg left</div>
          ${actionsHtml || ''}
        </div>
      </div>`;
}


function emptyNote(text) {
    return `<p class="empty-note">${esc(text)}</p>`;
}


/* ============================================================
   VIEW NAVIGATION
============================================================ */

// Which data each view needs refreshed when it is opened.
const VIEW_LOADERS = {
    home: () => { loadHomeHighlights(); markSidebar('home'); },
    marketplace: loadMarketplace,
    cart: renderCart,
    compare: loadCompare,
    buyerorders: loadBuyerOrders,
    buyerpayments: loadBuyerPayments,
    finddriver: loadFindDrivers,
    postjob: initPostJobForm,
    myjobs: loadMyJobs,
    findajob: loadFindJobs,
    favorites: loadFavorites,
    weather: loadWeatherAlerts,
    messages: loadMessages,
    recommended: loadRecommended,
    myproducts: loadMyProducts,
    farmerorders: loadFarmerOrders,
    delivery: loadDeliveryTracking,
    analytics: loadAnalytics,
    tips: loadTips,
    expert: loadExpert,
    driverjobs: loadDriverJobs,
    driverdeliveries: loadDriverDeliveries,
    drivercompleted: loadDriverCompleted,
    drivervehicles: loadDriverVehicles,
    driverearnings: loadDriverEarnings,
    driverreviews: loadDriverReviews,
    driverprofile: loadDriverProfile,
    adminoverview: loadAdminOverview,
    adminusers: loadAdminUsers,
    adminproducts: loadAdminProducts,
    adminorders: loadAdminOrders,
    adminpayments: loadAdminPayments,
    admincontent: loadAdminContent,
    adminquestions: loadAdminQuestions,
    adminmessages: loadAdminMessages,
    adminsettings: loadAdminSettings
};


function switchView(view) {

    const role = appState.user && appState.user.role;

    // A driver has no farming/buyer views — shared links lead back to their dashboard.
    if (role === 'driver' && ['weather', 'tips', 'expert', 'marketplace', 'compare',
                              'buyerorders', 'favorites', 'recommended',
                              'myproducts', 'farmerorders', 'delivery', 'analytics'].includes(view)) {
        view = 'home';
    }

    document.querySelectorAll('.section-view').forEach(section => {
        section.classList.remove('active');
    });

    const el = document.getElementById('view-' + view);

    if (el) {
        el.classList.add('active');
    }

    markSidebar(view);
    markTopNav(view);

    const loader = VIEW_LOADERS[view];

    if (loader) {
        try {
            loader();
        } catch (err) {
            console.error('Could not load view', view, err);
        }
    }

    window.scrollTo({ top: 0, behavior: 'smooth' });

    return false;
}


function markSidebar(view) {
    document.querySelectorAll('.side-link').forEach(link => {
        link.classList.toggle('active', link.dataset.view === view);
    });
}


function markTopNav(view) {
    document.querySelectorAll('nav.mainnav a[data-nav]').forEach(link => {
        link.classList.toggle('active', link.dataset.nav === view);
    });
}


/* ============================================================
   WIRING: sidebar + top nav clicks respond
============================================================ */

document.addEventListener('click', (event) => {

    const link = event.target.closest('[data-view]');

    if (link) {
        event.preventDefault();
        switchView(link.dataset.view);
        return;
    }

    const navLink = event.target.closest('nav.mainnav a[data-nav]');

    if (navLink) {
        event.preventDefault();
        switchView(navLink.dataset.nav);
    }
});


/* ============================================================
   DATA LOADING
============================================================ */

function unwrap(data) {
    // DRF pagination -> plain array
    if (Array.isArray(data)) return data;
    if (data && Array.isArray(data.results)) return data.results;
    return [];
}


async function loadAllAppData(user) {

    if (!user) return;

    if (user.role === 'admin') {
        loadAdminOverview();
        return;
    }

    const tasks = [
        loadSummary(),
        loadProducts(),
        loadWeatherAlerts()
    ];

    if (user.role === 'buyer') {
        tasks.push(loadFavorites(), loadMessages(), loadBuyerOrders());
    }

    if (user.role === 'farmer') {
        tasks.push(
            loadMyProducts(),
            loadFarmerOrders(),
            loadMessages(),
            loadTips(),
            loadAnalytics(),
            loadSalesChart('salesChart', 'farmerIncomeHome', 'farmerTopCropHome')
        );
    }

    await Promise.all(tasks.map(p => p.catch(err => console.error(err))));

    loadHomeHighlights();
}


async function loadSummary() {
    const data = await apiFetch('/api/dashboard/summary/');
    appState.summary = data;

    if (data.role === 'buyer') {
        setText('buyerOrderCount', data.my_orders);
        setText('buyerPendingCount', data.pending_orders ?? 0);
        setText('buyerPaidCount', data.paid_orders ?? 0);
        setText('buyerApprovedCount', data.approved_orders ?? 0);
        setText('buyerCompletedCount', data.completed_orders ?? 0);
        setText('buyerCancelledCount', data.cancelled_orders ?? 0);
        setText('buyerFavCount', data.favorite_farmers);
        setText('buyerMsgCount', data.unread_messages);
        setText('homeBuyerOrders', data.my_orders);

        const recBox = document.getElementById('buyerRecentPurchases');
        if (recBox) {
            const recent = data.recent_purchases || [];
            recBox.innerHTML = recent.length
                ? recent.map(o => `
                    <div class="rec-item clickable" style="justify-content:space-between;" onclick="switchView('buyerorders')">
                      <div><b>${esc(o.order_reference)}</b> · ${esc(o.product_name)} (${o.quantity_kg}kg)</div>
                      <div><b>${money(o.grand_total)}</b> ${paymentPill(o.payment_status)}</div>
                    </div>`).join('')
                : emptyNote('No purchases yet.');
        }

        const badge = document.getElementById('msgDot');
        if (badge) badge.style.display = data.unread_messages ? 'block' : 'none';
    }

    if (data.role === 'farmer') {
        setText('farmerIncomeHome', money(data.total_income));
        setText('farmerStatTotalProd', data.total_products ?? 0);
        setText('farmerStatActiveProd', data.active_products ?? 0);
        setText('farmerStatOutStock', data.out_of_stock_products ?? 0);
        setText('farmerStatTotalOrders', data.total_orders ?? 0);
        setText('farmerStatPendingOrders', data.pending_orders ?? 0);
        setText('farmerStatPaidOrders', data.paid_orders ?? 0);
        setText('farmerStatApprovedOrders', data.approved_orders ?? 0);
        setText('farmerStatCompletedOrders', data.completed_orders ?? 0);
        setText('farmerStatTotalSales', data.total_sales ?? 0);
        setText('farmerStatRevenue', money(data.total_revenue ?? data.total_income ?? 0));
        setText('farmerStatUnreadMsg', data.unread_messages ?? 0);
        const badge = document.getElementById('msgDot');
        if (badge) badge.style.display = data.unread_messages ? 'block' : 'none';
    }

    if (data.role === 'driver') {
        renderDriverSummary(data);
    }

    const notifDot = document.getElementById('notifDot');
    if (notifDot) {
        notifDot.style.display = data.unread_notifications ? 'block' : 'none';
    }

    return data;
}


async function loadProducts() {
    const products = unwrap(await apiFetch('/api/products/'));
    appState.products = products;

    const grid = document.getElementById('featuredGrid');

    if (grid) {
        grid.innerHTML = products.length
            ? products.slice(0, 6).map(p => listingCard(p, `<button class="btn small" onclick="openContact('${esc(p.farmer_name)}',${p.id},${p.farmer})">Contact Farmer</button>`)).join('')
            : emptyNote('No produce has been listed yet.');
    }

    setText('homeBuyerListings', products.length);

    // Location filter is built from the real listing locations
    const locationSelect = document.getElementById('filterLocation');

    if (locationSelect) {
        const places = [...new Set(products.map(p => p.location).filter(Boolean))];
        locationSelect.innerHTML = '<option value="">All Locations</option>' +
            places.map(loc => `<option>${esc(loc)}</option>`).join('');
    }

    return products;
}


async function loadHomeHighlights() {

    const summary = appState.summary;
    const role = appState.user && appState.user.role;

    if (!role) return;

    if (role === 'driver' && summary && summary.role === 'driver') {
        setText('homeDriverActive', summary.active_jobs);
        setText('homeDriverJobs', summary.available_jobs);
        setText('homeDriverEarnings', Number(summary.total_earnings || 0).toLocaleString('en-KE'));
    }

    const weatherEl = document.getElementById(
        role === 'buyer' ? 'homeWeatherHeadlineBuyer' : 'homeWeatherHeadline'
    );

    if (weatherEl) {
        const first = appState.weather[0];
        weatherEl.textContent = first ? first.headline : 'No active alerts';
    }

    const prices = appState.marketPrices;

    if (prices.length) {
        const latest = prices[0];
        setText('homePriceHeadline', `${latest.crop_name} at ${money(latest.price_per_kg)}/kg`);
    }
}


/* ============================================================
   MARKETPLACE + COMPARE
============================================================ */

async function loadMarketplace() {

    if (!appState.products.length) await loadProducts();

    renderMarketplace();

    const search = document.getElementById('searchInput');
    const location = document.getElementById('filterLocation');
    const sort = document.getElementById('sortPrice');

    if (search && !search.dataset.wired) {
        search.dataset.wired = '1';
        search.addEventListener('input', renderMarketplace);
        location.addEventListener('change', renderMarketplace);
        sort.addEventListener('change', renderMarketplace);
    }
}


function renderMarketplace() {

    const term = (document.getElementById('searchInput')?.value || '').toLowerCase().trim();
    const location = document.getElementById('filterLocation')?.value || '';
    const sort = document.getElementById('sortPrice')?.value || '';

    let items = appState.products.filter(p => {
        const matchesTerm = !term ||
            `${p.name} ${p.category} ${p.description} ${p.farmer_name}`.toLowerCase().includes(term);
        const matchesLocation = !location || p.location === location;
        return matchesTerm && matchesLocation;
    });

    if (sort === 'low') items = items.slice().sort((a, b) => a.price_per_kg - b.price_per_kg);
    if (sort === 'high') items = items.slice().sort((a, b) => b.price_per_kg - a.price_per_kg);

    const grid = document.getElementById('marketGrid');

    if (grid) {
        grid.innerHTML = items.length
            ? items.map(p => listingCard(p, `
                <div class="inline-actions" style="margin-top:8px;">
                  <button class="btn small" onclick="promptAddToCart(${p.id})">🛒 Add to Cart</button>
                  <button class="btn small gold" onclick="placeOrder(${p.id})">Buy Now</button>
                  <button class="btn small outline" onclick="openContact('${esc(p.farmer_name)}',${p.id},${p.farmer})">Ask Farmer</button>
                </div>
              `)).join('')
            : emptyNote('No produce matches your search. Try a different crop or location.');
    }

    setText(
        'marketStatus',
        items.length
            ? `${items.length} listing${items.length === 1 ? '' : 's'} available`
            : 'Nothing found for this search.'
    );
}


async function loadCompare() {

    const [products, prices] = await Promise.all([
        appState.products.length ? Promise.resolve(appState.products) : loadProducts(),
        apiFetch('/api/market-prices/').then(unwrap).catch(() => [])
    ]);

    appState.marketPrices = prices;

    if (prices.length) {
        const latest = prices[0];
        setText('homePriceHeadline', `${latest.crop_name} at ${money(latest.price_per_kg)}/kg`);
    }

    appState.compareSource = { products, prices };

    renderComparePrices();

    const input = document.getElementById('compareSearch');

    if (input && !input.dataset.wired) {
        input.dataset.wired = '1';
        input.addEventListener('input', renderComparePrices);
    }
}


function renderComparePrices() {

    const grid = document.getElementById('comparePricesGrid');

    if (!grid) return;

    const source = appState.compareSource || { products: appState.products, prices: appState.marketPrices };
    const term = (document.getElementById('compareSearch')?.value || '').toLowerCase().trim();

    // Group farmer listings by crop so the same crop can be compared
    const groups = {};

    source.products.forEach(p => {
        if (term && !p.name.toLowerCase().includes(term)) return;
        const key = p.name.toLowerCase();
        (groups[key] = groups[key] || []).push(p);
    });

    const cards = Object.values(groups).map(offers => {
        const sorted = offers.slice().sort((a, b) => a.price_per_kg - b.price_per_kg);
        const best = sorted[0];
        const worst = sorted[sorted.length - 1];
        const saving = worst.price_per_kg - best.price_per_kg;

        return `
          <div class="listing-card">
            <div class="info">
              <h4>${esc(best.name)}</h4>
              <div class="price">${money(best.price_per_kg)} <small>/kg best price</small></div>
              <div class="by">Save up to ${money(saving)}/kg vs the highest offer</div>
              ${sorted.map(o => `
                <div class="by" style="display:flex;justify-content:space-between;gap:8px;padding:5px 0;border-bottom:1px dashed var(--line);">
                  <span>${esc(o.farmer_name)} · ${esc(o.location)}</span>
                  <b>${money(o.price_per_kg)}</b>
                </div>`).join('')}
              <button class="btn small" style="margin-top:8px;" onclick="placeOrder(${best.id})">Order from ${esc(best.farmer_name)}</button>
            </div>
          </div>`;
    });

    grid.innerHTML = cards.length
        ? cards.join('')
        : emptyNote('No crops to compare yet. Listings will show up here as farmers add produce.');
}


async function loadRecommended() {

    const [products, prices] = await Promise.all([
        appState.products.length ? Promise.resolve(appState.products) : loadProducts(),
        appState.marketPrices.length ? Promise.resolve(appState.marketPrices) : apiFetch('/api/market-prices/').then(unwrap).catch(() => [])
    ]);

    const list = document.getElementById('recommendedCropsList');

    if (!list) return;

    // Recommended = crops actually available now, cheapest first
    const cheapest = {};

    products.forEach(p => {
        const key = p.name.toLowerCase();
        if (!cheapest[key] || p.price_per_kg < cheapest[key].price_per_kg) cheapest[key] = p;
    });

    const rows = Object.values(cheapest)
        .sort((a, b) => a.price_per_kg - b.price_per_kg)
        .slice(0, 6)
        .map(p => `
          <div class="rec-item clickable" onclick="switchView('marketplace')">
            <span class="emoji">🌾</span>
            <div>
              <strong>${esc(p.name)} — from ${money(p.price_per_kg)}/kg</strong>
              <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">
                ${esc(p.quantity_kg)}kg available from ${esc(p.farmer_name)} in ${esc(p.location)}.
                ${prices.some(mp => mp.crop_name.toLowerCase() === p.name.toLowerCase())
                    ? 'Tracked in market prices this week.'
                    : 'New listing this week.'}
              </p>
            </div>
          </div>`);

    list.innerHTML = rows.length
        ? rows.join('')
        : emptyNote('No crops available right now. Check back after farmers post new listings.');
}


/* ============================================================
   BUYER: ORDERS, FAVORITES, MESSAGES
============================================================ */

async function loadBuyerOrders() {

    const body = document.getElementById('buyerOrdersBody');
    if (!body) return;

    const orders = unwrap(await apiFetch('/api/orders/'));
    appState.buyerOrders = orders;

    body.innerHTML = orders.length
        ? orders.map(o => `
            <tr>
              <td><b>${esc(o.order_reference || '#' + o.id)}</b></td>
              <td>${esc(o.farmer_name)}</td>
              <td>${esc(o.product_name)}</td>
              <td>${o.quantity_kg}kg</td>
              <td><span class="muted">${money(o.total_price)} + ${money(o.delivery_fee)} deliv.</span></td>
              <td><b>${money(o.grand_total)}</b></td>
              <td>${paymentPill(o.payment_status)}</td>
              <td>${approvalPill(o.approval_status)}</td>
              <td>${statusPill(o.status)}</td>
              <td>${payActionButton(o)}</td>
            </tr>`).join('')
        : '<tr><td colspan="10">You have not placed any orders yet. <a href="#" onclick="switchView(\'marketplace\');return false;" style="color:var(--leaf-700);font-weight:700;">Browse the marketplace →</a></td></tr>';

    setText('buyerOrderCount', orders.length);
    setText('homeBuyerOrders', orders.length);
}


function paymentPill(status) {
    const map = {
        paid: 'good',
        success: 'good',
        unpaid: 'warn',
        pending: 'warn',
        processing: 'warn',
        failed: 'bad',
        cancelled: 'bad',
        refunded: 'bad'
    };
    return `<span class="pill ${map[status] || ''}">${esc(String(status || 'unpaid').replace(/_/g, ' '))}</span>`;
}


function approvalPill(status) {
    const map = {
        approved: 'good',
        pending: 'warn',
        rejected: 'bad'
    };
    const labelMap = {
        approved: 'Approved',
        pending: 'Pending Admin Approval',
        rejected: 'Rejected'
    };
    return `<span class="pill ${map[status] || 'warn'}">${esc(labelMap[status] || status || 'Pending')}</span>`;
}


function payActionButton(order) {
    const btns = [];
    if (order.payment_status === 'paid') {
        btns.push(`<button class="btn small outline" onclick="viewOrderReceipt(${order.id})">Receipt</button>`);
    } else if (order.status !== 'cancelled' && order.approval_status !== 'rejected') {
        if (order.payment_status === 'pending') {
            btns.push(`<button class="btn small outline" onclick="openPayModal(${order.id})">Retry / Check</button>`);
        } else {
            btns.push(`<button class="btn small gold" onclick="openPayModal(${order.id})">Pay M-Pesa</button>`);
        }
    }
    btns.push(`<button class="btn small outline" onclick="viewOrderDetails(${order.id})">Details</button>`);
    if (order.payment_status !== 'paid' && order.status === 'pending') {
        btns.push(`<button class="btn small danger" onclick="cancelBuyerOrder(${order.id})">Cancel</button>`);
    }
    return `<div class="inline-actions" style="flex-wrap:wrap;gap:4px;">${btns.join('')}</div>`;
}


async function viewOrderReceipt(orderId) {
    try {
        const list = await apiFetch(`/api/orders/${orderId}/payments/`);
        const successPay = (list || []).find(p => p.status === 'success') || (list || [])[0];
        if (!successPay) {
            showToast('No payment record found for this order.');
            return;
        }
        showPaymentConfirmationModal(successPay);
    } catch (err) {
        showToast('Could not load receipt: ' + err.message);
    }
}


async function ensurePaymentConfig() {
    if (!appState.paymentConfig) {
        try {
            appState.paymentConfig = await apiFetch('/api/payments/config/');
        } catch (err) {
            appState.paymentConfig = { delivery_fee: 250, mode: 'live' };
        }
    }
    return appState.paymentConfig;
}


async function openPayModal(orderId) {
    const order = (appState.buyerOrders || []).find(o => o.id === orderId) || {};
    const phone = (appState.user && appState.user.phone) || '';

    openModal({
        title: `M-Pesa Checkout — ${order.order_reference || 'ORD-' + orderId}`,
        body: `
            <div class="rec-list" style="margin-bottom:12px;">
              <div class="rec-item" style="justify-content:space-between;"><span>Product (${esc(order.product_name || 'Order')} × ${order.quantity_kg || 1}kg)</span><b>${money(order.total_price)}</b></div>
              <div class="rec-item" style="justify-content:space-between;"><span>Delivery Charges</span><b>${money(order.delivery_fee)}</b></div>
              <div class="rec-item" style="justify-content:space-between;background:#e1f0d8;"><span>Total Amount</span><b>${money(order.grand_total)}</b></div>
            </div>
            <label class="field-label">M-Pesa Phone Number</label>
            <input id="payPhone" class="input" type="tel" placeholder="0712345678 or 254712345678" value="${esc(phone)}">
            <div id="payStatus" style="margin-top:12px;"></div>`,
        confirmText: 'Pay with M-Pesa',
        onConfirm: () => payOrder(orderId)
    });
}


async function payOrder(orderId) {
    const phoneEl = document.getElementById('payPhone');
    const statusEl = document.getElementById('payStatus');
    const confirmBtn = document.getElementById('appModalConfirm');
    const phone = phoneEl ? phoneEl.value.trim() : '';

    if (!/^(0|\+?254|254)?[17]\d{8}$/.test(phone.replace(/\s/g, ''))) {
        if (statusEl) statusEl.innerHTML = '<div class="banner bad">Enter a valid Safaricom number (07… or 01… or 254…).</div>';
        return;
    }

    if (confirmBtn) confirmBtn.disabled = true;
    if (statusEl) statusEl.innerHTML = '<div class="banner">Sending M-Pesa STK Push…</div>';

    try {
        const payment = await apiFetch('/api/payments/initiate/', {
            method: 'POST',
            body: JSON.stringify({ order: orderId, phone })
        });
        await handlePostInitiatePayment(payment, statusEl, document.getElementById('simOutcome')?.value || 'success');
    } catch (err) {
        if (statusEl) statusEl.innerHTML = `<div class="banner bad">${esc(err.message)}</div>`;
        if (confirmBtn) confirmBtn.disabled = false;
    }
}


async function handlePostInitiatePayment(payment, statusEl, simOutcome = 'success') {
    if (payment.mode === 'simulate') {
        const simBody = simOutcome === 'success'
            ? { success: true }
            : simOutcome === 'cancelled'
                ? { success: false, result_code: 1032, result_desc: 'Request cancelled by user' }
                : { success: false, result_code: 1, result_desc: 'The balance is insufficient for the transaction.' };
        const res = await apiFetch(`/api/payments/${payment.id}/simulate/`, {
            method: 'POST',
            body: JSON.stringify(simBody),
        });
        const settled = res.payment || payment;
        await finalizePaymentUi(settled, statusEl);
        return;
    }

    if (statusEl) {
        statusEl.innerHTML = `
          <div class="banner warn">
            📲 STK Push sent to <b>${esc(payment.phone_number)}</b>.<br>
            Enter your M-Pesa PIN on your phone. Waiting for Safaricom confirmation…
          </div>`;
    }
    showToast('STK Push sent — enter your M-Pesa PIN 📲');

    // Poll Safaricom callback status up to 45 seconds
    let settled = payment;
    for (let attempt = 0; attempt < 18; attempt++) {
        await new Promise(r => setTimeout(r, 2500));
        try {
            settled = await apiFetch(`/api/payments/${payment.id}/`);
            if (['success', 'failed', 'cancelled'].includes(settled.status)) {
                break;
            }
        } catch (err) {
            console.warn('Polling payment status:', err);
        }
    }
    await finalizePaymentUi(settled, statusEl);
}


async function finalizePaymentUi(payment, statusEl) {
    const confirmBtn = document.getElementById('appModalConfirm');
    if (confirmBtn) confirmBtn.disabled = false;

    if (payment.status === 'success') {
        closeModal();
        renderBuyerConfirmationBanner(payment);
        showPaymentConfirmationModal(payment);
        await Promise.all([loadBuyerOrders(), loadBuyerPayments(), loadSummary()]);
        showToast('Payment successful! Awaiting administrator approval ✅');
    } else if (payment.status === 'cancelled' || payment.status === 'failed') {
        if (statusEl) {
            statusEl.innerHTML = `<div class="banner bad">Payment ${esc(payment.status)}: ${esc(payment.result_desc || 'Transaction was not completed.')}</div>`;
        }
        await Promise.all([loadBuyerOrders(), loadBuyerPayments()]);
    } else {
        if (statusEl) {
            statusEl.innerHTML = `<div class="banner warn">Still awaiting M-Pesa PIN confirmation. Check My Orders or Payment History in a moment.</div>`;
        }
        await loadBuyerOrders();
    }
}


function renderBuyerConfirmationBanner(payment) {
    const box = document.getElementById('buyerPaymentConfirmationBox');
    if (!box) return;
    const paidDate = payment.transaction_date || payment.completed_at || payment.created_at;
    box.innerHTML = `
      <div class="banner ok" style="padding:16px;border:1.5px solid var(--leaf-600);">
        <div style="font-size:1rem;margin-bottom:8px;">
          ✅ Payment successful! Your M-Pesa transaction has been received. Your order is awaiting administrator approval.
        </div>
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;font-weight:600;font-size:0.84rem;">
          <div>Order Reference: <b>${esc(payment.order_reference || 'ORD-' + payment.order)}</b></div>
          <div>Amount Paid: <b>${money(payment.amount)}</b></div>
          <div>M-Pesa Receipt: <b>${esc(payment.mpesa_receipt || '—')}</b></div>
          <div>Payment Date: <b>${paidDate ? new Date(paidDate).toLocaleString() : '—'}</b></div>
          <div>Payment Status: ${paymentPill('paid')}</div>
          <div>Order Approval: ${approvalPill(payment.order_approval_status || 'pending')}</div>
        </div>
      </div>`;
}


function showPaymentConfirmationModal(payment) {
    const paidDate = payment.transaction_date || payment.completed_at || payment.created_at;
    openModal({
        title: '✅ Payment Confirmation',
        body: `
          <div class="banner ok" style="margin-bottom:14px;">
            Payment successful! Your M-Pesa transaction has been received. Your order is awaiting administrator approval.
          </div>
          <div class="rec-list">
            <div class="rec-item" style="justify-content:space-between;"><span>Order Reference</span><b>${esc(payment.order_reference || 'ORD-' + payment.order)}</b></div>
            <div class="rec-item" style="justify-content:space-between;"><span>Amount Paid</span><b>${money(payment.amount)}</b></div>
            <div class="rec-item" style="justify-content:space-between;"><span>M-Pesa Receipt Number</span><b>${esc(payment.mpesa_receipt || '—')}</b></div>
            <div class="rec-item" style="justify-content:space-between;"><span>Payment Date</span><b>${paidDate ? new Date(paidDate).toLocaleString() : '—'}</b></div>
            <div class="rec-item" style="justify-content:space-between;"><span>Payment Status</span>${paymentPill(payment.status === 'success' ? 'paid' : payment.status)}</div>
            <div class="rec-item" style="justify-content:space-between;"><span>Order Approval Status</span>${approvalPill(payment.order_approval_status || 'pending')}</div>
          </div>`,
        confirmText: 'View My Orders',
        onConfirm: () => {
            closeModal();
            switchView('buyerorders');
        }
    });
}


async function loadBuyerPayments() {
    const body = document.getElementById('buyerPaymentsBody');
    if (!body) return;

    const list = unwrap(await apiFetch('/api/payments/'));
    body.innerHTML = list.length
        ? list.map(p => {
            const dt = p.transaction_date || p.completed_at || p.created_at;
            return `
              <tr>
                <td>${dt ? new Date(dt).toLocaleString() : '—'}</td>
                <td><b>${esc(p.order_reference || 'ORD-' + p.order)}</b></td>
                <td>${esc(p.product_name || '—')}</td>
                <td>${esc(p.phone_number || '—')}</td>
                <td><b>${money(p.amount)}</b></td>
                <td><code>${esc(p.mpesa_receipt || '—')}</code></td>
                <td>${paymentPill(p.status === 'success' ? 'paid' : p.status)}</td>
                <td>${approvalPill(p.order_approval_status)}</td>
                <td>${p.status === 'success'
                    ? `<button class="btn small outline" onclick="viewPaymentDetailById(${p.id})">Receipt</button>`
                    : `<span class="muted">${esc((p.result_desc || '').slice(0, 40))}</span>`}</td>
              </tr>`;
        }).join('')
        : '<tr><td colspan="9">No M-Pesa transactions yet.</td></tr>';
}


async function viewPaymentDetailById(paymentId) {
    try {
        const p = await apiFetch(`/api/payments/${paymentId}/`);
        showPaymentConfirmationModal(p);
    } catch (err) {
        showToast('Could not load transaction: ' + err.message);
    }
}


async function loadFavorites() {

    const grid = document.getElementById('favoriteGrid');
    if (!grid) return;

    const favorites = unwrap(await apiFetch('/api/favorite-farms/'));
    appState.favorites = favorites;

    grid.innerHTML = favorites.length
        ? favorites.map(f => `
            <div class="listing-card">
              <div class="info">
                <h4>${esc(f.farmer_name)} ${f.farmer_verified ? '<span class="pill good">Verified</span>' : ''}</h4>
                <div class="by">${esc(f.farmer_location || 'Kenya')}</div>
                <button class="btn small" onclick="openContact('${esc(f.farmer_name)}',null,${f.farmer})">Message Farm</button>
              </div>
            </div>`).join('')
        : emptyNote('No favorite farms yet. Contact a farmer from the marketplace to start saving farms.');

    setText('buyerFavCount', favorites.length);
}


async function loadMessages() {
    const listEl = document.getElementById('msgThreadsList');
    if (!listEl) return;

    const threads = unwrap(await apiFetch('/api/messages/conversations/'));
    appState.conversations = threads;

    const totalUnread = threads.reduce((sum, t) => sum + (t.unread_count || 0), 0);
    const badge = document.getElementById('msgDot');
    if (badge) badge.style.display = totalUnread ? 'block' : 'none';
    setText('buyerMsgCount', totalUnread);
    setText('farmerStatUnreadMsg', totalUnread);
    setText('driverUnreadMsgCount', totalUnread);

    if (!threads.length) {
        listEl.innerHTML = emptyNote('No conversations yet. Click “New Message” or “Contact Farmer” on a listing.');
        const bodyEl = document.getElementById('msgThreadBody');
        if (bodyEl) bodyEl.innerHTML = emptyNote('No messages yet.');
        return;
    }

    listEl.innerHTML = threads.map(t => {
        const active = appState.activeThreadKey === t.thread_key;
        const initials = (t.other_user_name || '?').slice(0, 2).toUpperCase();
        const avatarHtml = t.other_user_avatar
            ? `<img src="${esc(t.other_user_avatar)}" alt="" style="width:36px;height:36px;border-radius:50%;object-fit:cover;">`
            : `<div style="width:36px;height:36px;border-radius:50%;background:var(--leaf-700);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:0.8rem;">${esc(initials)}</div>`;
        return `
          <div onclick="openThread('${esc(t.thread_key)}')" style="cursor:pointer;padding:10px;border-radius:10px;margin-bottom:6px;display:flex;gap:10px;align-items:center;background:${active ? '#e6f3dc' : '#fff'};border:1px solid ${active ? 'var(--leaf-600)' : '#ece5d3'};">
            ${avatarHtml}
            <div style="flex:1;min-width:0;">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <strong style="font-size:0.86rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(t.other_user_name)}</strong>
                ${t.unread_count ? `<span class="pill warn">${t.unread_count}</span>` : ''}
              </div>
              <div style="font-size:0.72rem;color:var(--leaf-800);font-weight:600;">${esc(t.other_user_role)} · ${esc(t.context_label)}</div>
              <div style="font-size:0.76rem;color:var(--ink-soft);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(t.last_message)}</div>
            </div>
          </div>`;
    }).join('');

    const targetKey = appState.activeThreadKey && threads.some(t => t.thread_key === appState.activeThreadKey)
        ? appState.activeThreadKey
        : threads[0].thread_key;
    openThread(targetKey, false);
}


async function openThread(threadKey, markRead = true) {
    appState.activeThreadKey = threadKey;
    const thread = (appState.conversations || []).find(t => t.thread_key === threadKey);
    if (!thread) return;

    const header = document.getElementById('msgThreadHeader');
    const bodyEl = document.getElementById('msgThreadBody');
    const formEl = document.getElementById('msgReplyForm');
    const me = appState.user || {};

    if (header) {
        header.innerHTML = `
          <div>
            <strong>${esc(thread.other_user_name)}</strong>
            <span class="pill" style="margin-left:6px;">${esc(thread.other_user_role)}</span>
            <div style="font-size:0.76rem;color:var(--ink-soft);">${esc(thread.context_label)}</div>
          </div>
          ${thread.unread_count ? `<button class="btn small outline" onclick="markActiveThreadRead()">Mark Read</button>` : ''}`;
    }

    if (bodyEl) {
        bodyEl.innerHTML = thread.messages.map(m => {
            const mine = m.sender === me.id;
            return `
              <div style="align-self:${mine ? 'flex-end' : 'flex-start'};max-width:78%;background:${mine ? '#dcf2d0' : '#ffffff'};border:1px solid ${mine ? '#b6dba3' : '#e5ddc8'};padding:9px 12px;border-radius:12px;">
                <div style="font-size:0.74rem;font-weight:700;color:var(--ink-soft);margin-bottom:3px;">${mine ? 'You' : esc(m.sender_name)}</div>
                <div style="font-size:0.86rem;white-space:pre-wrap;">${esc(m.body)}</div>
                <div style="font-size:0.68rem;color:var(--ink-soft);margin-top:4px;text-align:right;">${new Date(m.created_at).toLocaleString()}</div>
              </div>`;
        }).join('');
        bodyEl.scrollTop = bodyEl.scrollHeight;
    }

    if (formEl) formEl.style.display = 'flex';

    if (markRead && thread.unread_count > 0) {
        await markActiveThreadRead();
    }
}


async function markActiveThreadRead() {
    const thread = (appState.conversations || []).find(t => t.thread_key === appState.activeThreadKey);
    if (!thread) return;
    try {
        await apiFetch('/api/messages/mark-thread-read/', {
            method: 'POST',
            body: JSON.stringify({
                other_user_id: thread.other_user_id,
                product: thread.product,
                job: thread.job,
                transport_request: thread.transport_request,
            }),
        });
        thread.unread_count = 0;
        loadMessages();
    } catch (err) {
        console.warn(err);
    }
}


async function sendThreadReply(event) {
    event.preventDefault();
    const input = document.getElementById('msgReplyInput');
    const text = (input?.value || '').trim();
    const thread = (appState.conversations || []).find(t => t.thread_key === appState.activeThreadKey);
    if (!text || !thread) return false;

    try {
        await apiFetch('/api/messages/', {
            method: 'POST',
            body: JSON.stringify({
                recipient: thread.other_user_id,
                product: thread.product || null,
                job: thread.job || null,
                transport_request: thread.transport_request || null,
                order: thread.order || null,
                body: text,
            }),
        });
        input.value = '';
        await loadMessages();
        showToast('Reply sent ✔');
    } catch (err) {
        showToast('Could not send reply: ' + err.message);
    }
    return false;
}


/* ============================================================
   FARMER: PRODUCTS, ORDERS, DELIVERY, ANALYTICS, TIPS, EXPERT
============================================================ */

async function loadMyProducts() {

    const table = document.getElementById('myProductsTable');
    if (!table) return;

    const body = table.querySelector('tbody');
    const products = unwrap(await apiFetch('/api/products/mine/'));
    appState.myProducts = products;

    body.innerHTML = products.length
        ? products.map(p => `
            <tr>
              <td><b>${esc(p.name)}</b><br><span class="muted" style="font-size:0.74rem;">${esc(p.category || 'Produce')}</span></td>
              <td>${money(p.price_per_kg)}</td>
              <td>${p.quantity_kg} kg</td>
              <td>${esc(p.location)}</td>
              <td>${statusPill(p.status)}</td>
              <td>
                <div class="inline-actions" style="gap:4px;flex-wrap:wrap;">
                  <button class="btn small outline" onclick="openEditProductModal(${p.id})">Edit</button>
                  <button class="btn small outline" onclick="toggleProductActiveStatus(${p.id}, '${esc(p.status)}')">${p.status === 'inactive' ? 'Activate' : 'Deactivate'}</button>
                  <button class="btn small danger" onclick="deleteFarmerProduct(${p.id})">Delete</button>
                </div>
              </td>
            </tr>`).join('')
        : '<tr><td colspan="6">You have not added any products yet — use the form below.</td></tr>';
}


async function loadFarmerOrders() {

    const body = document.getElementById('farmerOrdersBody');
    if (!body) return;

    const orders = unwrap(await apiFetch('/api/orders/incoming/'));
    const notice = document.getElementById('farmerPendingApprovalNotice');
    const pendingCount = (appState.summary && appState.summary.pending_approval_orders) || 0;
    if (notice) {
        notice.innerHTML = pendingCount
            ? `<div class="banner warn">⏳ ${pendingCount} paid order${pendingCount === 1 ? '' : 's'} currently awaiting administrator approval before appearing here for dispatch.</div>`
            : '';
    }

    body.innerHTML = orders.length
        ? orders.map(o => `
            <tr>
              <td><b>${esc(o.order_reference || '#' + o.id)}</b></td>
              <td>${esc(o.buyer_name)}</td>
              <td>${esc(o.product_name)}</td>
              <td>${o.quantity_kg}kg</td>
              <td>${money(o.total_price)}</td>
              <td>${paymentPill(o.payment_status)}</td>
              <td>${approvalPill(o.approval_status)}</td>
              <td>${statusPill(o.status)}</td>
              <td>${nextStatusButton(o)}</td>
            </tr>`).join('')
        : '<tr><td colspan="9">No admin-approved orders ready for processing yet.</td></tr>';
}


function nextStatusButton(order) {
    if (order.payment_status !== 'paid' || order.approval_status !== 'approved') {
        return '<span class="muted">Awaiting Admin Approval</span>';
    }
    const next = {
        approved: 'in_transit',
        paid: 'in_transit',
        in_transit: 'delivered'
    }[order.status];

    if (!next) return '<span class="pill good">Complete</span>';

    return `<button class="btn small gold" onclick="updateOrderStatus(${order.id},'${next}')">Mark ${next.replace('_', ' ')}</button>`;
}


async function updateOrderStatus(id, status) {
    try {
        await apiFetch(`/api/orders/${id}/status/`, {
            method: 'PATCH',
            body: JSON.stringify({ status })
        });
        showToast(`Order #${id} marked ${status.replace('_', ' ')} ✔`);
        await loadFarmerOrders();
        loadDeliveryTracking();
    } catch (err) {
        showToast('Could not update order: ' + err.message);
    }
}


async function loadDeliveryTracking() {

    const list = document.getElementById('deliveryTrackingList');
    if (!list) return;

    const orders = unwrap(await apiFetch('/api/orders/incoming/'));

    const active = orders.filter(o => o.status !== 'cancelled');

    list.innerHTML = active.length
        ? active.map(o => {
            const steps = ['pending', 'paid', 'in_transit', 'delivered'];
            const position = steps.indexOf(o.status);
            const progress = steps.map((s, i) => `
              <span class="pill ${i <= position ? 'good' : ''}">${s.replace('_', ' ')}</span>
            `).join(' → ');

            return `
              <div class="rec-item" style="align-items:flex-start;">
                <span class="emoji">🚚</span>
                <div style="flex:1;">
                  <strong>#${o.id} · ${esc(o.product_name)} → ${esc(o.buyer_name)}</strong>
                  <p style="margin:6px 0 0;font-size:0.82rem;">${progress}</p>
                  <p class="meta" style="font-size:0.76rem;color:var(--ink-soft);margin:6px 0 0;">${esc(o.quantity_kg)}kg · ${money(o.total_price)} · updated ${new Date(o.updated_at).toLocaleString()}</p>
                </div>
              </div>`;
        }).join('')
        : emptyNote('No deliveries to track yet. Orders you receive will appear here.');
}


async function loadSalesChart(canvasId, incomeId, cropId) {

    const data = await apiFetch('/api/analytics/sales/');
    const monthly = data.monthly_income || [];

    setText(incomeId, money(data.paid_sales_total ?? data.total_income));
    setText(cropId, data.top_crop || 'No sales yet');
    if (canvasId === 'salesChart2') {
        setText('analyticsPaidCount', data.paid_orders_count || 0);
        setText('analyticsApprovedIncome', money(data.approved_sales_total || 0));
        setText('analyticsApprovedCount', data.approved_orders_count || 0);
        const pendingCnt = data.pending_approval_count || 0;
        setText('analyticsPendingApprovalCount', `${pendingCnt} order${pendingCnt === 1 ? '' : 's'}`);
    }

    const canvas = document.getElementById(canvasId);

    if (!canvas) return;

    if (typeof Chart === 'undefined') {
        // Chart library unavailable (offline/CDN blocked): show the numbers instead of a blank chart.
        const box = canvas.parentElement;
        if (box && !box.dataset.fallback) {
            box.dataset.fallback = '1';
            const summary = monthly.length
                ? monthly.map(m => `${m.month}: ${money(m.income)}`).join('  ·  ')
                : 'No paid sales in the last 6 months yet.';
            box.innerHTML = `<p style="margin:0;font-size:0.85rem;color:var(--ink-soft);">${esc(summary)}</p>`;
        }
        return data;
    }

    const key = canvasId === 'salesChart2' ? 'salesChart2' : 'salesChart';

    if (appState[key]) appState[key].destroy();

    appState[key] = new Chart(canvas, {
        type: 'line',
        data: {
            labels: monthly.length ? monthly.map(m => m.month) : ['No data'],
            datasets: [{
                label: 'Income (KSh)',
                data: monthly.length ? monthly.map(m => Number(m.income)) : [0],
                borderColor: '#1b6d3b',
                backgroundColor: 'rgba(46,158,75,0.15)',
                fill: true,
                tension: 0.35
            }]
        },
        options: {
            responsive: true,
            plugins: { legend: { display: false } },
            scales: { y: { beginAtZero: true } }
        }
    });

    return data;
}


async function loadAnalytics() {
    const data = await loadSalesChart('salesChart2', 'analyticsTotalIncome', 'analyticsBestSeller');
    setText('farmerIncomeHome', money(data.total_income));
    setText('farmerTopCropHome', data.top_crop || 'No sales yet');
    setText('analyticsPendingPayCount', data.pending_payments_count ?? 0);
    setText('analyticsPendingPayTotal', money(data.pending_payments_total ?? 0));
    setText('analyticsCompletedCount', `${data.completed_orders_count ?? 0} completed deliveries`);

    const bestBody = document.getElementById('analyticsBestProductsBody');
    if (bestBody) {
        const best = data.best_selling_products || [];
        bestBody.innerHTML = best.length
            ? best.map(b => `<tr><td>${esc(b.name)}</td><td>${b.units_sold} kg</td><td>${b.orders_count}</td><td><b>${money(b.revenue)}</b></td></tr>`).join('')
            : '<tr><td colspan="4">No paid sales yet.</td></tr>';
    }

    const txBody = document.getElementById('analyticsRecentTxBody');
    if (txBody) {
        const txs = data.recent_transactions || [];
        txBody.innerHTML = txs.length
            ? txs.map(t => `<tr><td><b>${esc(t.order_reference)}</b></td><td>${esc(t.buyer_name)}</td><td>${esc(t.product_name)}</td><td><b>${money(t.amount)}</b></td><td>${approvalPill(t.approval_status)}</td></tr>`).join('')
            : '<tr><td colspan="5">No paid transactions yet.</td></tr>';
    }
}


async function loadTips() {

    const [tips, weather] = await Promise.all([
        apiFetch('/api/farming-tips/').then(unwrap).catch(() => []),
        apiFetch('/api/weather-alerts/').then(unwrap).catch(() => [])
    ]);

    const list = document.getElementById('farmingTipsList');

    if (list) {
        list.innerHTML = tips.length
            ? tips.map(t => `
                <div class="rec-item" style="align-items:flex-start;">
                  <span class="emoji">${esc(t.icon || '🌱')}</span>
                  <div><strong>${esc(t.title)}</strong>
                  <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">${esc(t.body)}</p></div>
                </div>`).join('')
            : emptyNote('No farming tips have been published yet.');
    }

    const row = document.getElementById('tipsWeatherRow');

    if (row) {
        row.innerHTML = weather.length
            ? weather.slice(0, 3).map(w => alertCard(w)).join('')
            : '<div class="alert-card"><span class="emoji">🌤️</span><div><div class="label">Weather</div><div class="value">No active alerts</div></div></div>';
    }

    loadDiseaseReports('diseaseReportsList');
}


function alertCard(w) {
    const cls = w.severity === 'severe' ? 'warn' : w.severity === 'warning' ? 'gold' : '';
    return `<div class="alert-card ${cls}"><span class="emoji">${w.severity === 'severe' ? '⛈️' : '🌦️'}</span><div><div class="label">${esc(w.region)}</div><div class="value">${esc(w.headline)}</div></div></div>`;
}


async function loadDiseaseReports(targetId) {

    const list = document.getElementById(targetId);
    if (!list) return;

    const reports = unwrap(await apiFetch('/api/disease-reports/').catch(() => []));

    list.innerHTML = reports.length
        ? reports.map(r => `
            <div class="rec-item" style="align-items:flex-start;">
              <span class="emoji">🍃</span>
              <div><strong>${esc(r.predicted_label || 'Pending diagnosis')}</strong>
              <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">${esc(r.recommendation || '')}</p></div>
            </div>`).join('')
        : emptyNote('No disease reports uploaded yet.');
}


async function loadExpert() {
    loadDiseaseReports('diseaseReportsList2');
    loadExpertQuestions();
}


async function loadExpertQuestions() {

    const list = document.getElementById('expertQuestionsList');
    if (!list) return;

    const questions = unwrap(await apiFetch('/api/expert-questions/').catch(() => []));

    list.innerHTML = questions.length
        ? questions.map(q => `
            <div class="rec-item" style="align-items:flex-start;">
              <span class="emoji">❓</span>
              <div><strong>${esc(q.question)}</strong>
              <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">${esc(q.answer || 'Waiting for an agronomist…')}</p></div>
            </div>`).join('')
        : emptyNote('No questions asked yet.');
}


async function askExpert() {

    const box = document.getElementById('expertQ');
    const question = (box && box.value.trim()) || '';

    if (!question) {
        showToast('Type your question first.');
        return;
    }

    try {
        await apiFetch('/api/expert-questions/', {
            method: 'POST',
            body: JSON.stringify({ question })
        });
        if (box) box.value = '';
        showToast('Question sent to the agronomist ✔');
        loadExpertQuestions();
    } catch (err) {
        showToast('Could not send question: ' + err.message);
    }
}


async function uploadDiseaseImage(event) {

    const file = event.target.files && event.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('image', file);

    try {
        const report = await apiFetch('/api/disease-reports/', {
            method: 'POST',
            body: formData
        });
        showToast(`Diagnosis: ${report.predicted_label || 'uploaded'}`);
        loadDiseaseReports('diseaseReportsList');
    } catch (err) {
        showToast('Upload failed: ' + err.message);
    }
}


function uploadDiseaseImage2(event) {
    return uploadDiseaseImage(event).then(() => loadDiseaseReports('diseaseReportsList2'));
}


/* ============================================================
   WEATHER (farmer + buyer)
============================================================ */

async function loadWeatherAlerts() {

    const weather = unwrap(await apiFetch('/api/weather-alerts/').catch(() => []));
    const tips = await apiFetch('/api/farming-tips/').then(unwrap).catch(() => []);

    appState.weather = weather;
    appState.tips = tips;

    const details = document.getElementById('weatherAlertDetailsList');

    if (details) {
        details.innerHTML = weather.length
            ? weather.map(w => `
                <div class="rec-item" style="align-items:flex-start;">
                  <span class="emoji">${w.severity === 'severe' ? '⛈️' : '🌦️'}</span>
                  <div>
                    <strong>${esc(w.headline)} — ${esc(w.region)}</strong>
                    <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">${esc(w.detail || '')}</p>
                    <span class="pill ${w.severity === 'severe' ? 'bad' : 'warn'}">${esc(w.severity)}</span>
                  </div>
                </div>`).join('')
            : emptyNote('No active weather alerts for your region right now.');
    }

    const row = document.getElementById('weatherAlertRow');

    if (row) {
        const advice = tips.length ? tips[0].title : 'No Alerts';
        row.innerHTML = `
          <div class="alert-card"><span class="emoji">🌤️</span><div><div class="label">Active Alerts</div><div class="value">${weather.length}</div></div></div>
          <div class="alert-card"><span class="emoji">🌱</span><div><div class="label">Farming Advice</div><div class="value">${esc(advice)}</div></div></div>
          <div class="alert-card ${weather.length ? 'warn' : 'gold'}"><span class="emoji">⚠️</span><div><div class="label">Risk Level</div><div class="value">${weather.length ? esc(weather[0].severity) : 'No Alerts'}</div></div></div>`;
    }

    loadHomeHighlights();

    return weather;
}


/* ============================================================
   DRIVER DASHBOARD
============================================================ */

function renderDriverSummary(data) {
    setText('driverTotalReqCount', data.total_requests ?? 0);
    setText('driverAcceptedCount', data.accepted_requests ?? 0);
    setText('driverActiveCount', data.active_jobs);
    setText('driverAvailableCount', data.available_jobs);
    setText('driverCompletedCount', data.completed_jobs);
    setText('driverCancelledCount', data.cancelled_deliveries ?? 0);
    setText('driverEarningsCount', money(data.total_earnings));
    setText('driverAvailStatus', data.is_available === false ? 'Unavailable' : 'Available');
    setText('driverUnreadMsgCount', data.unread_messages ?? 0);
    setText('driverRatingCount', `${data.average_rating} ★`);
    setText('driverVehicleCount', (data.vehicles || []).length);

    setText('homeDriverActive', data.active_jobs);
    setText('homeDriverJobs', data.available_jobs);
    setText('homeDriverEarnings', Number(data.total_earnings || 0).toLocaleString('en-KE'));

    const msgDot = document.getElementById('msgDot');
    if (msgDot && data.unread_messages !== undefined) {
        msgDot.style.display = data.unread_messages ? 'block' : 'none';
    }

    const banner = document.getElementById('driverVerificationBanner');

    if (banner) {
        if (!data.has_profile) {
            banner.innerHTML = '<div class="banner bad">Your driver profile is missing. Complete your driver registration so you can accept jobs.</div>';
        } else if (data.verification_status === 'verified') {
            banner.innerHTML = '<div class="banner ok">✅ Verified driver — you can accept and deliver jobs.</div>';
        } else if (data.verification_status === 'rejected') {
            banner.innerHTML = '<div class="banner bad">Your verification was rejected. Please update your documents and contact support.</div>';
        } else {
            banner.innerHTML = '<div class="banner warn">⏳ Your documents are under review. You can see jobs, but accepting jobs unlocks after verification.</div>';
        }
    }
}


function deliveryRecItem(t) {
    return `
      <div class="rec-item delivery-row">
        <span class="emoji">🚚</span>
        <div style="flex:1;">
          <div class="route">${esc(t.pickup_town)} → ${esc(t.destination_town)}</div>
          <div class="meta">Job #${t.id} · ${esc(t.product)} · ${esc(t.quantity_kg)}kg · ${money(t.fee)} · pickup ${esc(t.pickup_date)}</div>
          <div class="meta">Farmer contact: ${esc(t.contact)}</div>
        </div>
        ${statusPill(t.status.toLowerCase().replace(/ /g, '_'))}
      </div>`;
}


async function loadDriverJobs() {

    const list = document.getElementById('driverJobsList');
    if (!list) return;

    const data = await loadSummary();
    const jobs = data.available_deliveries || [];

    // Accepting needs a verified driver and a vehicle big enough for the load.
    const verified = data.verification_status === 'verified';

    if (!jobs.length) {
        list.innerHTML = emptyNote('There are no open transport jobs right now. New requests will appear here.');
        return;
    }

    if (!verified) {
        list.innerHTML = '<div class="banner warn" style="margin-bottom:12px;">Accepting jobs unlocks once your driver documents are verified.</div>';
    }

    list.innerHTML = jobs.map(j => `
        <div class="rec-item" style="align-items:flex-start;">
          <span class="emoji">🚚</span>
          <div style="flex:1;">
            <strong>${esc(j.pickup_town)} → ${esc(j.destination_town)}</strong>
            <p class="meta" style="font-size:0.78rem;color:var(--ink-soft);font-weight:600;margin:3px 0 0;">
              Job #${j.id} · ${esc(j.product)} · ${esc(j.quantity_kg)}kg
              (est. ${esc(j.estimated_weight_kg)}kg) · ${money(j.fee)} · pickup ${esc(j.pickup_date)}
            </p>
            <p class="meta" style="font-size:0.78rem;color:var(--ink-soft);font-weight:600;margin:2px 0 0;">
              Pickup: ${esc(j.pickup_location)} · Farmer: ${esc(j.farmer_name)}
            </p>
            <div style="display:flex;gap:8px;margin-top:10px;">
              <button class="btn small gold" ${verified ? '' : 'disabled'} onclick="acceptJob(${j.id}, this)">Accept Job</button>
              <button class="btn small outline" onclick="declineJob(${j.id}, this)">Decline</button>
            </div>
          </div>
        </div>`).join('');
}


async function acceptJob(id, button) {

    if (button) button.disabled = true;

    try {
        await apiFetch(`/api/transport/${id}/accept/`, { method: 'POST' });
        showToast('Job accepted — check Active Deliveries 🚚');
        appState.summary = null;
        await loadSummary();
        await loadDriverJobs();
    } catch (err) {
        if (button) button.disabled = false;
        showToast('Could not accept the job: ' + err.message);
    }
}


async function declineJob(id, button) {

    if (button) button.disabled = true;

    try {
        await apiFetch(`/api/transport/${id}/decline/`, { method: 'POST' });
        showToast('Job declined');
        await loadDriverJobs();
    } catch (err) {
        if (button) button.disabled = false;
        showToast('Could not decline the job: ' + err.message);
    }
}


async function loadDriverDeliveries() {

    const list = document.getElementById('driverActiveList');
    if (!list) return;

    const data = await loadSummary();
    const active = data.active_deliveries || [];

    list.innerHTML = active.length
        ? active.map(t => {
            const st = t.transport_status || 'accepted';
            const nextMap = {
                accepted: { next: 'picked_up', label: 'Mark Picked Up' },
                driver_assigned: { next: 'picked_up', label: 'Mark Picked Up' },
                pickup_confirmed: { next: 'picked_up', label: 'Mark Picked Up' },
                picked_up: { next: 'in_transit', label: 'Mark In Transit' },
                in_transit: { next: 'delivered', label: 'Mark Delivered' },
                delivered: { next: 'completed', label: 'Complete Delivery' },
            };
            const nxt = nextMap[st];
            return `
              <div class="rec-item delivery-row" style="align-items:flex-start;">
                <span class="emoji">🚚</span>
                <div style="flex:1;">
                  <div class="route"><b>${esc(t.pickup_town)} → ${esc(t.destination_town)}</b> ${statusPill(st)}</div>
                  <div class="meta">Job #${t.id} · ${esc(t.product)} · ${esc(t.quantity_kg)}kg · ${money(t.fee)} · pickup ${esc(t.pickup_date)}</div>
                  <div class="meta">Customer: ${esc(t.contact)} ${t.contact_phone ? `(${esc(t.contact_phone)})` : ''}</div>
                  ${t.special_instructions ? `<div class="meta">Notes: ${esc(t.special_instructions)}</div>` : ''}
                  <div class="inline-actions" style="margin-top:8px;gap:6px;flex-wrap:wrap;">
                    ${nxt ? `<button class="btn small gold" onclick="updateDriverDeliveryStatus(${t.id}, '${nxt.next}', this)">${nxt.label}</button>` : ''}
                    ${t.contact_user_id ? `<button class="btn small outline" onclick="openQuickMessageModal(${t.contact_user_id}, '${esc(t.contact)}', {transport_request:${t.id}})">✉️ Message Customer</button>` : ''}
                  </div>
                </div>
              </div>`;
        }).join('')
        : emptyNote('You have no active deliveries. Accept a job to start one.');
}


async function loadDriverCompleted() {

    const list = document.getElementById('driverCompletedList');
    if (!list) return;

    const data = appState.summary || await loadSummary();

    list.innerHTML = (data.completed_deliveries || []).length
        ? data.completed_deliveries.map(deliveryRecItem).join('')
        : emptyNote('No completed deliveries yet.');
}


async function loadDriverVehicles() {

    const body = document.getElementById('driverVehiclesBody');
    if (!body) return;

    const vehicles = unwrap(await apiFetch('/api/driver/vehicles/'));
    appState.driverVehicles = vehicles;

    body.innerHTML = vehicles.length
        ? vehicles.map(v => `
            <tr>
              <td>
                <div style="display:flex;align-items:center;gap:8px;">
                  ${v.photo_url ? `<img src="${esc(v.photo_url)}" alt="" style="width:42px;height:32px;object-fit:cover;border-radius:6px;">` : ''}
                  <div><b>${esc(v.make_model)}</b><br><code style="font-size:0.76rem;">${esc(v.registration_number)}</code> (${v.year})</div>
                </div>
              </td>
              <td>${esc(v.vehicle_type_display || v.vehicle_type)}</td>
              <td>${Number(v.max_capacity_kg).toLocaleString()} kg</td>
              <td>${v.insurance_status ? '<span class="pill good">Valid</span>' : '<span class="pill bad">Missing</span>'}</td>
              <td>${v.inspection_status ? '<span class="pill good">Passed</span>' : '<span class="pill warn">Pending</span>'}</td>
              <td>${v.availability_status === 'available' ? '<span class="pill good">Available</span>' : `<span class="pill warn">${esc(v.availability_display || v.availability_status)}</span>`}</td>
              <td>
                <div class="inline-actions" style="gap:4px;flex-wrap:wrap;">
                  <button class="btn small outline" onclick="openVehicleModal(${v.id})">Edit</button>
                  <button class="btn small outline" onclick="toggleVehicleAvailability(${v.id}, '${esc(v.availability_status)}')">${v.availability_status === 'available' ? 'Set Unavailable' : 'Set Available'}</button>
                  <button class="btn small danger" onclick="deleteDriverVehicle(${v.id})">Delete</button>
                </div>
              </td>
            </tr>`).join('')
        : '<tr><td colspan="7">No vehicles registered yet. Click “+ Add Vehicle” above to add your first vehicle.</td></tr>';
}


async function loadDriverEarnings() {

    const summaryRow = document.getElementById('driverEarningsSummary');
    const body = document.getElementById('driverEarningsBody');

    if (!summaryRow || !body) return;

    const data = appState.summary || await loadSummary();
    const earnings = data.earnings || [];
    const paid = earnings.filter(e => e.status === 'Paid').reduce((n, e) => n + Number(e.amount), 0);
    const pending = earnings.filter(e => e.status !== 'Paid').reduce((n, e) => n + Number(e.amount), 0);

    summaryRow.innerHTML = `
      <div class="alert-card gold"><span class="emoji">💰</span><div><div class="label">Total</div><div class="value">${money(data.total_earnings)}</div></div></div>
      <div class="alert-card"><span class="emoji">✅</span><div><div class="label">Paid</div><div class="value">${money(paid)}</div></div></div>
      <div class="alert-card warn"><span class="emoji">⏳</span><div><div class="label">Pending</div><div class="value">${money(pending)}</div></div></div>`;

    body.innerHTML = earnings.length
        ? earnings.map(e => `
            <tr>
              <td>${esc(e.created_at)}</td>
              <td>${money(e.amount)}</td>
              <td>${statusPill(e.status.toLowerCase())}</td>
              <td>${esc(e.reference || '—')}</td>
            </tr>`).join('')
        : '<tr><td colspan="4">No earnings recorded yet. Payouts appear after a delivery is completed.</td></tr>';
}


async function loadDriverReviews() {

    const list = document.getElementById('driverReviewsList');
    const summary = document.getElementById('driverRatingSummary');

    if (!list) return;

    const data = appState.summary || await loadSummary();
    const reviews = data.reviews || [];

    if (summary) {
        summary.innerHTML = `<strong>${esc(data.average_rating)} ★</strong> average from ${data.total_reviews} review${data.total_reviews === 1 ? '' : 's'} · ${data.completed_jobs} completed deliveries`;
    }

    list.innerHTML = reviews.length
        ? reviews.map(r => `
            <div class="rec-item" style="align-items:flex-start;">
              <span class="emoji">${'⭐'.repeat(Math.min(r.rating, 5))}</span>
              <div><strong>${esc(r.reviewer)}</strong>
              <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">${esc(r.text || 'No written comment.')}</p>
              <span style="font-size:0.72rem;color:var(--ink-soft);">${esc(r.created_at)}</span></div>
            </div>`).join('')
        : emptyNote('No reviews yet. Reviews appear after farmers and buyers rate a completed delivery.');
}


async function loadDriverProfile() {
    try {
        const p = await apiFetch('/api/driver/profile/');
        appState.driverProfile = p;
        setText('drvName', p.full_name);
        setText('drvStatus', (p.verification_status || '').replace(/_/g, ' '));
        setText('drvCounty', p.county || '—');
        setText('drvTown', p.town || '—');
        setText('drvClass', p.driving_license_class || '—');
        setText('drvExperience', `${p.experience_years || 0} years`);
        setText('drvAreas', p.areas_served || '—');

        const toggleBtn = document.getElementById('drvAvailToggleBtn');
        if (toggleBtn) {
            toggleBtn.textContent = p.is_available ? '🟢 Available (Click to Set Unavailable)' : '🔴 Unavailable (Click to Set Available)';
        }

        const setVal = (id, val) => { const el = document.getElementById(id); if (el) el.value = val ?? ''; };
        setVal('drvEditFirstName', p.first_name);
        setVal('drvEditLastName', p.last_name);
        setVal('drvEditPhone', p.phone);
        setVal('drvEditCounty', p.county);
        setVal('drvEditTown', p.town);
        setVal('drvEditClass', p.driving_license_class);
        setVal('drvEditExp', p.experience_years);
        setVal('drvEditAreas', p.areas_served);
        setVal('drvEditAvailable', p.is_available ? 'true' : 'false');

        const docs = document.getElementById('driverDocsList');
        if (docs) {
            docs.innerHTML = `
              <div class="rec-item" style="justify-content:space-between;">
                <span>🪪 Driving Licence No: <b>${esc(p.driving_license_number || '—')}</b></span>
                ${p.driving_license_photo_url ? `<a href="${esc(p.driving_license_photo_url)}" target="_blank" class="btn small outline">View Licence Photo</a>` : '<span class="muted">No licence photo uploaded</span>'}
              </div>`;
        }
    } catch (err) {
        console.warn('Could not load driver profile:', err);
    }
}


/* ============================================================
   ADMIN OVERVIEW
============================================================ */

async function loadAdminOverview() {

    try {
        const data = await apiFetch('/api/dashboard/summary/');
        setText('adminStatUsers', data.total_users);
        setText('adminStatProducts', data.total_products);
        setText('adminStatOrders', data.total_orders);
        setText('adminStatQuestions', data.pending_questions);
        setText('adminStatPendingApprovals', data.pending_approvals ?? 0);
        setText('adminStatRevenue', money(data.collected_total || 0));
        const notifDot = document.getElementById('notifDot');
        if (notifDot) notifDot.style.display = data.unread_notifications ? 'block' : 'none';
    } catch (err) {
        console.error(err);
    }
}


async function loadAdminUsers() {

    const body = document.querySelector('#adminUsersTable tbody');
    if (!body) return;

    const users = unwrap(await apiFetch('/api/admin/users/'));

    body.innerHTML = users.length
        ? users.map(u => `
            <tr>
              <td>${esc(u.username)}</td>
              <td>${esc(u.email)}</td>
              <td>${statusPill(u.role)}</td>
              <td>${u.is_verified ? '<span class="pill good">Verified</span>' : '<span class="pill warn">Pending</span>'}</td>
              <td><button class="btn small outline" onclick="toggleUserVerify(${u.id})">${u.is_verified ? 'Unverify' : 'Verify'}</button></td>
            </tr>`).join('')
        : '<tr><td colspan="5">No users registered yet.</td></tr>';
}


async function toggleUserVerify(id) {
    try {
        await apiFetch(`/api/admin/users/${id}/verify/`, { method: 'PATCH' });
        showToast('User verification updated ✔');
        loadAdminUsers();
    } catch (err) {
        showToast('Could not update the user: ' + err.message);
    }
}


async function loadAdminProducts() {

    const body = document.querySelector('#adminProductsTable tbody');
    if (!body) return;

    const products = unwrap(await apiFetch('/api/admin/products/'));

    body.innerHTML = products.length
        ? products.map(p => `
            <tr>
              <td>${esc(p.name)}</td>
              <td>${esc(p.farmer_name)}</td>
              <td>${money(p.price_per_kg)}</td>
              <td>${statusPill(p.status)}</td>
              <td>${p.is_approved ? '<span class="pill good">Approved</span>' : '<span class="pill warn">Pending</span>'}</td>
              <td><button class="btn small outline" onclick="toggleProductApproval(${p.id})">${p.is_approved ? 'Unapprove' : 'Approve'}</button></td>
            </tr>`).join('')
        : '<tr><td colspan="6">No products listed yet.</td></tr>';
}


async function toggleProductApproval(id) {
    try {
        await apiFetch(`/api/admin/products/${id}/toggle_approval/`, { method: 'PATCH' });
        showToast('Listing approval updated ✔');
        loadAdminProducts();
    } catch (err) {
        showToast('Could not update the listing: ' + err.message);
    }
}


async function loadAdminOrders() {

    const body = document.querySelector('#adminOrdersTable tbody');
    if (!body) return;

    const orders = unwrap(await apiFetch('/api/admin/orders/'));

    body.innerHTML = orders.length
        ? orders.map(o => `
            <tr>
              <td><b>${esc(o.order_reference || '#' + o.id)}</b></td>
              <td>${esc(o.buyer_name)}</td>
              <td>${esc(o.farmer_name)}</td>
              <td>${esc(o.product_name)} (${o.quantity_kg}kg)</td>
              <td><b>${money(o.grand_total)}</b></td>
              <td>${paymentPill(o.payment_status)}</td>
              <td>${approvalPill(o.approval_status)}</td>
              <td>${statusPill(o.status)}</td>
              <td>${adminOrderActions(o)}</td>
            </tr>`).join('')
        : '<tr><td colspan="9">No orders placed yet.</td></tr>';
}


function adminOrderActions(order) {
    if (order.payment_status === 'paid' && order.approval_status === 'pending') {
        return `<div class="inline-actions">
          <button class="btn small" onclick="openAdminDecisionModal(${order.id}, 'approve')">Approve</button>
          <button class="btn small danger" onclick="openAdminDecisionModal(${order.id}, 'reject')">Reject</button>
        </div>`;
    }
    if (order.approved_by_name) {
        return `<span class="muted">by ${esc(order.approved_by_name)}</span>`;
    }
    return '<span class="muted">—</span>';
}


function filterAdminPayments(statusFilter, btn) {
    appState.adminPayFilter = statusFilter || '';
    document.querySelectorAll('[data-pay-filter]').forEach(el => {
        el.classList.toggle('outline', el !== btn);
    });
    loadAdminPayments();
}


async function loadAdminPayments() {
    const search = (document.getElementById('adminPaySearch')?.value || '').trim();
    const params = new URLSearchParams();
    if (appState.adminPayFilter) params.set('status', appState.adminPayFilter);
    if (search) params.set('search', search);
    const qs = params.toString() ? `?${params.toString()}` : '';

    const [summary, pendingOrders, txList, audit] = await Promise.all([
        apiFetch('/api/admin/payments/summary/').catch(() => ({})),
        apiFetch('/api/admin/orders/?payment_status=paid&approval_status=pending').then(unwrap).catch(() => []),
        apiFetch('/api/admin/payments/' + qs).then(unwrap).catch(() => []),
        apiFetch('/api/admin/orders/audit-trail/').catch(() => []),
    ]);

    const counts = summary.counts || {};
    setText('adminPayAllCount', counts.all || 0);
    setText('adminPaySuccessCount', counts.success || 0);
    setText('adminPaySuccessTotal', money(summary.collected_total || 0));
    setText('adminPayPendingCount', counts.pending || 0);
    setText('adminPayFailedCount', counts.failed || 0);
    setText('adminPayCancelledCount', counts.cancelled || 0);
    setText('adminPayAwaitingCount', summary.pending_admin_approval || 0);

    const pendingBody = document.getElementById('adminPendingApprovalBody');
    if (pendingBody) {
        pendingBody.innerHTML = pendingOrders.length
            ? pendingOrders.map(o => `
                <tr>
                  <td><b>${esc(o.order_reference || 'ORD-' + o.id)}</b></td>
                  <td>${esc(o.buyer_name)}</td>
                  <td>${esc(o.farmer_name)}</td>
                  <td>${esc(o.product_name)} (${o.quantity_kg}kg)</td>
                  <td><b>${money(o.grand_total)}</b></td>
                  <td><code>${esc(o.mpesa_receipt || '—')}</code></td>
                  <td>${o.paid_at ? new Date(o.paid_at).toLocaleString() : '—'}</td>
                  <td>${adminOrderActions(o)}</td>
                </tr>`).join('')
            : '<tr><td colspan="8">No paid orders awaiting administrator approval.</td></tr>';
    }

    appState.adminPaymentsCache = txList;
    const txBody = document.getElementById('adminPaymentsBody');
    if (txBody) {
        txBody.innerHTML = txList.length
            ? txList.map(p => {
                const dt = p.transaction_date || p.completed_at || p.created_at;
                return `
                  <tr>
                    <td>#${p.id}</td>
                    <td><b>${esc(p.order_reference || 'ORD-' + p.order)}</b></td>
                    <td>${esc(p.buyer_name || '—')}</td>
                    <td>${esc(p.phone_number || '—')}</td>
                    <td><b>${money(p.amount)}</b></td>
                    <td><code>${esc(p.mpesa_receipt || '—')}</code></td>
                    <td>${paymentPill(p.status)}</td>
                    <td>${approvalPill(p.order_approval_status)}</td>
                    <td>${dt ? new Date(dt).toLocaleString() : '—'}</td>
                    <td><button class="btn small outline" onclick="viewAdminPaymentDetails(${p.id})">Inspect</button></td>
                  </tr>`;
            }).join('')
            : '<tr><td colspan="10">No transactions match this filter.</td></tr>';
    }

    const auditBody = document.getElementById('adminAuditTrailBody');
    if (auditBody) {
        auditBody.innerHTML = (audit || []).length
            ? audit.map(a => `
                <tr>
                  <td>${new Date(a.created_at).toLocaleString()}</td>
                  <td><b>${esc(a.order_reference)}</b></td>
                  <td>${esc(a.product_name)}</td>
                  <td>${esc(a.buyer_name)}</td>
                  <td>${money(a.amount)}</td>
                  <td>${approvalPill(a.decision)}</td>
                  <td>${esc(a.administrator)}</td>
                  <td>${esc(a.note || '—')}</td>
                </tr>`).join('')
            : '<tr><td colspan="8">No administrative order decisions recorded yet.</td></tr>';
    }
}


function viewAdminPaymentDetails(paymentId) {
    const p = (appState.adminPaymentsCache || []).find(item => item.id === paymentId);
    if (!p) return;
    openModal({
        title: `Transaction #${p.id} (${p.order_reference})`,
        body: `
          <div class="rec-list" style="margin-bottom:10px;">
            <div class="rec-item" style="justify-content:space-between;"><span>CheckoutRequestID</span><code>${esc(p.checkout_request_id || '—')}</code></div>
            <div class="rec-item" style="justify-content:space-between;"><span>MerchantRequestID</span><code>${esc(p.merchant_request_id || '—')}</code></div>
            <div class="rec-item" style="justify-content:space-between;"><span>M-Pesa Receipt</span><code>${esc(p.mpesa_receipt || '—')}</code></div>
            <div class="rec-item" style="justify-content:space-between;"><span>Result</span><span>${esc(p.result_code || '—')}: ${esc(p.result_desc || '—')}</span></div>
          </div>
          <label class="field-label">Raw Callback Payload</label>
          <pre style="background:var(--cream);padding:10px;border-radius:8px;max-height:180px;overflow:auto;font-size:0.75rem;">${esc(JSON.stringify(p.raw_callback || {}, null, 2))}</pre>`,
        confirmText: 'Close',
        onConfirm: closeModal
    });
}


function openAdminDecisionModal(orderId, actionType) {
    const isApprove = actionType === 'approve';
    openModal({
        title: `${isApprove ? '✅ Approve' : '❌ Reject'} Paid Order #ORD-${orderId}`,
        body: `
          <p class="muted" style="margin-top:0;">
            ${isApprove
                ? 'Approving notifies the seller so they can process and deliver this paid order.'
                : 'Rejecting stops seller fulfillment, restores stock, and notifies the buyer.'}
          </p>
          <label class="field-label">${isApprove ? 'Approval Note (optional)' : 'Rejection Reason (required)'}</label>
          <textarea id="adminDecisionNote" class="input" rows="3" placeholder="${isApprove ? 'Verified payment receipt and order details.' : 'Explain why this order is rejected…'}"></textarea>
          <div id="adminDecisionError" style="margin-top:10px;"></div>`,
        confirmText: isApprove ? 'Approve Order' : 'Reject Order',
        onConfirm: () => submitAdminDecision(orderId, actionType)
    });
}


async function submitAdminDecision(orderId, actionType) {
    const note = (document.getElementById('adminDecisionNote')?.value || '').trim();
    const errEl = document.getElementById('adminDecisionError');
    if (actionType === 'reject' && !note) {
        if (errEl) errEl.innerHTML = '<div class="banner bad">Please enter a rejection reason.</div>';
        return;
    }
    try {
        const res = await apiFetch(`/api/admin/orders/${orderId}/${actionType}/`, {
            method: 'POST',
            body: JSON.stringify(actionType === 'approve' ? { note } : { reason: note }),
        });
        closeModal();
        showToast(res.detail || 'Order updated ✔');
        await Promise.all([loadAdminPayments(), loadAdminOrders(), loadAdminOverview()]);
    } catch (err) {
        if (errEl) errEl.innerHTML = `<div class="banner bad">${esc(err.message)}</div>`;
    }
}


async function loadAdminContent() {

    const [alerts, tips] = await Promise.all([
        apiFetch('/api/admin/weather-alerts/').then(unwrap).catch(() => []),
        apiFetch('/api/admin/farming-tips/').then(unwrap).catch(() => [])
    ]);

    const alertsList = document.getElementById('adminAlertsList');

    if (alertsList) {
        alertsList.innerHTML = alerts.length
            ? alerts.slice(0, 6).map(w => `
                <div class="rec-item"><span class="emoji">🌦️</span>
                <div><strong>${esc(w.headline)}</strong>
                <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">${esc(w.region)} · ${esc(w.severity)}</p></div></div>`).join('')
            : emptyNote('No weather alerts published yet.');
    }

    const tipsList = document.getElementById('adminTipsList');

    if (tipsList) {
        tipsList.innerHTML = tips.length
            ? tips.slice(0, 6).map(t => `
                <div class="rec-item"><span class="emoji">${esc(t.icon || '🌱')}</span>
                <div><strong>${esc(t.title)}</strong>
                <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">${esc(t.body)}</p></div></div>`).join('')
            : emptyNote('No farming tips published yet.');
    }
}


async function loadAdminQuestions() {

    const list = document.getElementById('adminQuestionsList');
    if (!list) return;

    const questions = unwrap(await apiFetch('/api/admin/questions/').catch(() => []));

    list.innerHTML = questions.length
        ? questions.map(q => `
            <div class="rec-item" style="align-items:flex-start;">
              <span class="emoji">❓</span>
              <div style="flex:1;">
                <strong>${esc(q.question)}</strong>
                <p style="margin:3px 0 0;font-size:0.78rem;color:var(--ink-soft);font-weight:600;">from ${esc(q.asked_by_name || '—')}</p>
                <p style="margin:4px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">${esc(q.answer || 'No answer yet.')}</p>
              </div>
              ${statusPill(q.status)}
            </div>`).join('')
        : emptyNote('No questions submitted yet.');
}


async function loadAdminMessages() {

    const list = document.getElementById('adminMessagesList');
    if (!list) return;

    const messages = unwrap(await apiFetch('/api/admin/messages/').catch(() => []));

    list.innerHTML = messages.length
        ? messages.slice(0, 30).map(m => `
            <div class="rec-item" style="align-items:flex-start;">
              <span class="emoji">✉️</span>
              <div><strong>${esc(m.sender_name)} → ${esc(m.recipient_name)}</strong>
              <p style="margin:3px 0 0;font-size:0.84rem;font-weight:500;">${esc(m.body)}</p></div>
            </div>`).join('')
        : emptyNote('No messages on the platform yet.');
}


async function loadAdminSettings() {

    // Settings are configuration-only: report the live state instead of faking inputs.
    const list = document.getElementById('adminSettingsList');
    if (!list) return;

    const summary = await apiFetch('/api/dashboard/summary/').catch(() => ({}));

    list.innerHTML = `
      <div class="rec-item"><span class="emoji">👥</span><div><strong>Accounts</strong>
        <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">${esc(summary.total_users || 0)} registered users</p></div></div>
      <div class="rec-item"><span class="emoji">📦</span><div><strong>Listings</strong>
        <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">${esc(summary.total_products || 0)} products across the marketplace</p></div></div>
      <div class="rec-item"><span class="emoji">💳</span><div><strong>Payments</strong>
        <p style="margin:3px 0 0;font-size:0.82rem;color:var(--ink-soft);font-weight:normal;">M-Pesa payouts are configured on the server.</p></div></div>`;
}


/* ============================================================
   BUYER ACTIONS: ORDER + CONTACT FARMER
============================================================ */

function cartStorageKey() {
    const uid = appState.user && appState.user.id;
    return uid ? `smart_agric_cart_${uid}` : 'smart_agric_cart_guest';
}


function loadCartFromStorage() {
    try {
        appState.cart = JSON.parse(localStorage.getItem(cartStorageKey()) || '[]') || [];
    } catch (err) {
        appState.cart = [];
    }
}


function saveCartToStorage() {
    localStorage.setItem(cartStorageKey(), JSON.stringify(appState.cart));
    updateCartBadges();
}


function updateCartBadges() {
    const totalItems = appState.cart.length;
    setText('topCartCount', totalItems);
    setText('sideCartCount', totalItems);
    setText('marketCartCount', totalItems);
}


function addItemToCartState(product, quantity) {
    const qty = Math.max(1, parseInt(quantity, 10) || 1);
    const existing = appState.cart.find(item => item.product.id === product.id);
    if (existing) {
        existing.quantity_kg = Math.min(product.quantity_kg, existing.quantity_kg + qty);
        existing.product = product;
    } else {
        appState.cart.push({ product, quantity_kg: Math.min(product.quantity_kg, qty) });
    }
    saveCartToStorage();
}


function promptAddToCart(productId, goCheckout = false) {
    const product = appState.products.find(p => p.id === productId);
    if (!product) return;

    openModal({
        title: `${goCheckout ? 'Order' : 'Add to Cart'}: ${product.name}`,
        body: `
          <p class="muted" style="margin-top:0;">${money(product.price_per_kg)}/kg · ${product.quantity_kg}kg available from ${esc(product.farmer_name)} (${esc(product.location)})</p>
          <label class="field-label">Quantity (kg)</label>
          <input id="cartQtyInput" class="input" type="number" min="1" max="${product.quantity_kg}" value="${Math.min(10, product.quantity_kg)}">
          <div id="cartAddErr" style="margin-top:8px;"></div>`,
        confirmText: goCheckout ? 'Continue to Checkout' : 'Add to Cart',
        onConfirm: () => {
            const qty = parseInt(document.getElementById('cartQtyInput')?.value || '0', 10);
            const errEl = document.getElementById('cartAddErr');
            if (!qty || qty < 1 || qty > product.quantity_kg) {
                if (errEl) errEl.innerHTML = `<div class="banner bad">Enter a quantity between 1 and ${product.quantity_kg}kg.</div>`;
                return;
            }
            addItemToCartState(product, qty);
            closeModal();
            showToast(`Added ${qty}kg of ${product.name} to cart 🛒`);
            if (goCheckout) {
                switchView('cart');
            }
        }
    });
}


async function placeOrder(productId) {
    promptAddToCart(productId, true);
}


function updateCartQty(productId, deltaOrExact, isExact = false) {
    const item = appState.cart.find(i => i.product.id === productId);
    if (!item) return;
    const nextQty = isExact ? parseInt(deltaOrExact, 10) : item.quantity_kg + deltaOrExact;
    if (!nextQty || nextQty < 1) {
        removeFromCart(productId);
        return;
    }
    item.quantity_kg = Math.min(item.product.quantity_kg, nextQty);
    saveCartToStorage();
    renderCart();
}


function removeFromCart(productId) {
    appState.cart = appState.cart.filter(i => i.product.id !== productId);
    saveCartToStorage();
    renderCart();
}


async function renderCart() {
    const container = document.getElementById('cartItemsContainer');
    const summaryBox = document.getElementById('cartCheckoutSummary');
    if (!container || !summaryBox) return;

    if (!appState.cart.length) {
        container.innerHTML = emptyNote('Your shopping cart is empty. Browse the marketplace to add fresh farm produce.');
        summaryBox.style.display = 'none';
        return;
    }

    const addressInput = document.getElementById('checkoutAddress');
    const phoneInput = document.getElementById('checkoutPhone');
    if (addressInput && !addressInput.value && appState.user) {
        addressInput.value = appState.user.location || '';
    }
    if (phoneInput && !phoneInput.value && appState.user) {
        phoneInput.value = appState.user.phone || '';
    }

    container.innerHTML = `
      <div class="table-scroll">
        <table class="data-table">
          <thead><tr><th>Product</th><th>Farmer</th><th>Price/kg</th><th>Quantity (kg)</th><th>Line Total</th><th>Remove</th></tr></thead>
          <tbody>
            ${appState.cart.map(item => `
              <tr>
                <td><b>${esc(item.product.name)}</b></td>
                <td>${esc(item.product.farmer_name)}</td>
                <td>${money(item.product.price_per_kg)}</td>
                <td>
                  <div class="inline-actions" style="align-items:center;">
                    <button class="btn small outline" onclick="updateCartQty(${item.product.id}, -1)">−</button>
                    <input type="number" min="1" max="${item.product.quantity_kg}" value="${item.quantity_kg}" style="width:68px;padding:4px 8px;" onchange="updateCartQty(${item.product.id}, this.value, true)">
                    <button class="btn small outline" onclick="updateCartQty(${item.product.id}, 1)">+</button>
                  </div>
                </td>
                <td><b>${money(item.product.price_per_kg * item.quantity_kg)}</b></td>
                <td><button class="btn small danger" onclick="removeFromCart(${item.product.id})">✕</button></td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>`;

    summaryBox.style.display = 'grid';

    try {
        const quote = await apiFetch('/api/orders/quote/', {
            method: 'POST',
            body: JSON.stringify({
                items: appState.cart.map(i => ({ product: i.product.id, quantity_kg: i.quantity_kg }))
            })
        });
        appState.lastQuote = quote;
        setText('checkoutSubtotal', money(quote.product_subtotal));
        setText('checkoutDeliveryFee', money(quote.delivery_fee));
        setText('checkoutGrandTotal', money(quote.grand_total));
        const errBox = document.getElementById('checkoutErrorBox');
        if (errBox) errBox.innerHTML = '';
    } catch (err) {
        const errBox = document.getElementById('checkoutErrorBox');
        if (errBox) errBox.innerHTML = `<div class="banner bad">${esc(err.message)}</div>`;
    }
}


async function submitCartCheckout() {
    if (!appState.cart.length) {
        showToast('Your cart is empty.');
        return;
    }

    const address = (document.getElementById('checkoutAddress')?.value || '').trim();
    const phone = (document.getElementById('checkoutPhone')?.value || '').trim();
    const errBox = document.getElementById('checkoutErrorBox');
    const payBtn = document.getElementById('checkoutPayBtn');

    if (errBox) errBox.innerHTML = '';

    if (!address) {
        if (errBox) errBox.innerHTML = '<div class="banner bad">Enter a delivery address or town.</div>';
        return;
    }
    if (!/^(0|\+?254|254)?[17]\d{8}$/.test(phone.replace(/\s/g, ''))) {
        if (errBox) errBox.innerHTML = '<div class="banner bad">Enter a valid Safaricom M-Pesa number (07… or 2547…).</div>';
        return;
    }

    if (payBtn) payBtn.disabled = true;
    try {
        const res = await apiFetch('/api/orders/checkout/', {
            method: 'POST',
            body: JSON.stringify({
                items: appState.cart.map(i => ({ product: i.product.id, quantity_kg: i.quantity_kg })),
                delivery_address: address,
                phone,
                initiate_payment: true,
                expected_total: appState.lastQuote ? appState.lastQuote.grand_total : undefined,
            })
        });

        appState.cart = [];
        saveCartToStorage();
        await loadProducts();

        const payment = res.payment;
        if (!payment) {
            switchView('buyerorders');
            return;
        }

        const simOutcome = document.getElementById('checkoutSimOutcome')?.value || 'success';
        openModal({
            title: `M-Pesa STK Push — ${esc(payment.order_reference)}`,
            body: `
              <div class="rec-list" style="margin-bottom:10px;">
                <div class="rec-item" style="justify-content:space-between;"><span>Product Subtotal</span><b>${money(res.product_subtotal)}</b></div>
                <div class="rec-item" style="justify-content:space-between;"><span>Delivery Charges</span><b>${money(res.delivery_fee)}</b></div>
                <div class="rec-item" style="justify-content:space-between;background:#e1f0d8;"><span>Total Amount</span><b>${money(res.grand_total)}</b></div>
              </div>
              <div id="checkoutStkStatus"><div class="banner">Processing M-Pesa prompt…</div></div>`,
            confirmText: 'Close',
            onConfirm: closeModal
        });

        await handlePostInitiatePayment(
            payment,
            document.getElementById('checkoutStkStatus'),
            simOutcome
        );
    } catch (err) {
        if (errBox) errBox.innerHTML = `<div class="banner bad">${esc(err.message)}</div>`;
    } finally {
        if (payBtn) payBtn.disabled = false;
    }
}


async function loadPublicMarketplace() {
    const grid = document.getElementById('publicMarketGrid');
    if (!grid) return;
    try {
        const products = unwrap(await fetch('/api/products/').then(r => r.json()));
        appState.publicProducts = products;
        const locSelect = document.getElementById('publicLocationFilter');
        if (locSelect) {
            const places = [...new Set(products.map(p => p.location).filter(Boolean))];
            locSelect.innerHTML = '<option value="">All Locations</option>' +
                places.map(loc => `<option>${esc(loc)}</option>`).join('');
        }
        renderPublicMarketplace();
    } catch (err) {
        setText('publicMarketStatus', 'Could not load marketplace preview.');
    }
}


function renderPublicMarketplace() {
    const grid = document.getElementById('publicMarketGrid');
    if (!grid) return;
    const term = (document.getElementById('publicSearchInput')?.value || '').toLowerCase().trim();
    const loc = document.getElementById('publicLocationFilter')?.value || '';
    const items = (appState.publicProducts || []).filter(p => {
        const matchTerm = !term || `${p.name} ${p.category} ${p.description} ${p.farmer_name}`.toLowerCase().includes(term);
        const matchLoc = !loc || p.location === loc;
        return matchTerm && matchLoc;
    });
    grid.innerHTML = items.length
        ? items.slice(0, 8).map(p => listingCard(p, `
            <button type="button" class="btn small" onclick="guestAddToCart(${p.id})">🛒 Add to Cart</button>
          `)).join('')
        : emptyNote('No produce matches your search right now.');
    setText('publicMarketStatus', `${items.length} fresh farm listing${items.length === 1 ? '' : 's'} available — log in as a buyer to place an order.`);
}


function guestAddToCart(productId) {
    const product = (appState.publicProducts || []).find(p => p.id === productId);
    if (product) {
        sessionStorage.setItem('pending_cart_item', JSON.stringify({ product, quantity_kg: Math.min(5, product.quantity_kg) }));
    }
    showToast('Please log in or register as a buyer to complete your order.');
    scrollToAuth('login');
}


async function openNotificationsModal() {
    try {
        const items = unwrap(await apiFetch('/api/notifications/'));
        openModal({
            title: '🔔 Notifications',
            body: items.length
                ? `<div class="rec-list" style="max-height:340px;overflow:auto;">
                    ${items.map(n => `
                      <div class="rec-item clickable" onclick="handleNotificationClick(${n.id}, '${esc(n.link_view || '')}')" style="align-items:flex-start;${n.is_read ? '' : 'border-color:var(--leaf-600);background:#eef7f0;'}">
                        <span class="emoji">${n.notification_type === 'order_approved' ? '✅' : n.notification_type === 'order_rejected' ? '❌' : n.notification_type === 'new_message' ? '✉️' : n.notification_type?.includes('job') ? '💼' : n.notification_type?.includes('delivery') ? '🚚' : '💳'}</span>
                        <div style="flex:1;">
                          <div style="font-size:0.84rem;font-weight:${n.is_read ? '500' : '700'};">${esc(n.message)}</div>
                          <div class="muted" style="font-size:0.72rem;margin-top:4px;">${new Date(n.created_at).toLocaleString()}</div>
                        </div>
                      </div>`).join('')}
                   </div>`
                : emptyNote('No notifications yet.'),
            confirmText: 'Mark All Read',
            onConfirm: async () => {
                await apiFetch('/api/notifications/read-all/', { method: 'POST' });
                const dot = document.getElementById('notifDot');
                if (dot) dot.style.display = 'none';
                closeModal();
                showToast('Notifications marked as read ✔');
            }
        });
    } catch (err) {
        showToast('Could not load notifications: ' + err.message);
    }
}


async function handleNotificationClick(notifId, linkView) {
    try {
        await apiFetch(`/api/notifications/${notifId}/read/`, { method: 'POST' });
    } catch (err) { /* ignore */ }
    closeModal();
    if (linkView) {
        switchView(linkView);
    }
    loadSummary();
}


let contactTarget = { farmerId: null, productId: null };

function openContact(farmerName, productId, farmerId) {

    const modal = document.getElementById('contactModal');

    if (!modal) return;

    contactTarget = { farmerId, productId };

    setText('modalTitle', `Contact ${farmerName || 'Farmer'}`);

    const box = document.getElementById('contactMsg');

    if (box) box.value = '';

    modal.classList.add('active');
}


async function sendContactMessage() {

    const box = document.getElementById('contactMsg');
    const body = (box && box.value.trim()) || '';

    if (!contactTarget.farmerId) {
        showToast('This farmer cannot be messaged from here.');
        return;
    }

    if (!body) {
        showToast('Write a message first.');
        return;
    }

    try {
        await apiFetch('/api/messages/', {
            method: 'POST',
            body: JSON.stringify({
                recipient: contactTarget.farmerId,
                product: contactTarget.productId,
                body
            })
        });
        closeModal();
        showToast('Message sent ✔');
        loadMessages();
    } catch (err) {
        showToast('Could not send message: ' + err.message);
    }
}


/* ============================================================
   PRODUCT IMAGE LIBRARY PICKER
============================================================ */

const LIB_CATEGORY_LABELS = {
    grains: 'Grains & Cereals',
    vegetables: 'Vegetables',
    fruits: 'Fruits',
    legumes: 'Legumes & Pulses',
    tubers: 'Tubers & Roots',
    herbs: 'Herbs & Spices',
    livestock: 'Livestock & Animal Products',
    supplies: 'Farm Supplies',
    other: 'Other'
};
let libImages = null;
let libCategory = 'all';
let libSelectedId = null;

async function ensureLibraryImages() {
    if (libImages) return libImages;
    libImages = await apiFetch('/api/product-images/').catch(() => []);
    return libImages;
}

function libFilteredImages() {
    const term = (document.getElementById('libSearch')?.value || '').toLowerCase().trim();
    return (libImages || []).filter(img => {
        if (libCategory !== 'all' && img.category !== libCategory) return false;
        if (!term) return true;
        return `${img.title} ${img.keywords}`.toLowerCase().includes(term);
    });
}

function renderLibCats() {
    const cats = [...new Set((libImages || []).map(i => i.category))];
    const el = document.getElementById('libCats');
    if (!el) return;
    el.innerHTML =
        `<button type="button" class="lib-cat ${libCategory === 'all' ? 'active' : ''}" onclick="setLibCategory('all')">All (${(libImages || []).length})</button>` +
        cats.map(c =>
            `<button type="button" class="lib-cat ${libCategory === c ? 'active' : ''}" onclick="setLibCategory('${c}')">${esc(LIB_CATEGORY_LABELS[c] || c)} (${(libImages || []).filter(i => i.category === c).length})</button>`
        ).join('');
}

function setLibCategory(cat) {
    libCategory = cat;
    renderLibCats();
    renderLibGrid();
}

function renderLibGrid() {
    const grid = document.getElementById('libGrid');
    if (!grid) return;
    const items = libFilteredImages();
    grid.innerHTML = items.length ? items.map(img => `
        <div class="lib-item ${libSelectedId === img.id ? 'selected' : ''}" onclick="selectLibImage(${img.id})" title="${esc(img.title)}">
            <img src="${esc(img.image_url)}" alt="${esc(img.title)}" loading="lazy">
            <div class="lib-item-name">${esc(img.title)}</div>
        </div>`).join('')
        : `<div class="lib-empty">No library images match — try another search or upload your own photo.</div>`;
}

function selectLibImage(id) {
    libSelectedId = id;
    renderLibGrid();
    const img = (libImages || []).find(i => i.id === id);
    const prev = document.getElementById('libPreview');
    if (prev && img) {
        prev.innerHTML = `
            <img src="${esc(img.image_url)}" alt="" style="max-width:160px;border-radius:10px;border:2px solid var(--leaf-600);">
            <div style="font-size:0.8rem;font-weight:600;margin-top:6px;">${esc(img.title)}</div>
            <div style="font-size:0.72rem;color:var(--ink-soft);">${esc(LIB_CATEGORY_LABELS[img.category] || img.category)}</div>`;
        prev.style.display = 'block';
    }
}

async function openImagePicker() {
    await ensureLibraryImages();
    // Pre-filter by whatever the farmer typed as product name / category
    const nameTerm = (document.getElementById('npName')?.value || document.getElementById('npCategory')?.value || '').toLowerCase();
    libCategory = 'all';
    libSelectedId = null;
    openModal({
        title: '🖼️ Choose Product Image',
        body: `
          <div class="lib-picker">
            <div class="lib-side">
              <input id="libSearch" class="lib-search" type="text" placeholder="Search e.g. cabbage, sukuma, maize…" value="${esc(nameTerm)}" oninput="renderLibGrid()">
              <div class="lib-cats" id="libCats"></div>
            </div>
            <div class="lib-main">
              <div class="lib-grid" id="libGrid"></div>
              <div class="lib-preview" id="libPreview" style="display:none;"></div>
            </div>
          </div>`,
        confirmText: 'Use Selected Image',
        onConfirm: applyLibImage
    });
    renderLibCats();
    renderLibGrid();
}

function applyLibImage() {
    const img = (libImages || []).find(i => i.id === libSelectedId);
    if (!img) { showToast('Pick an image first, or upload your own photo.'); return; }
    document.getElementById('npLibraryImage').value = img.id;
    document.getElementById('npImagePreviewImg').src = img.image_url;
    document.getElementById('npImagePreviewLabel').textContent = `Library: ${img.title}`;
    document.getElementById('npImagePreview').style.display = 'block';
    closeModal();
    showToast(`Image "${img.title}" selected ✔`);
}

function previewNpImage(input) {
    const file = input.files && input.files[0];
    if (!file) return;
    const url = URL.createObjectURL(file);
    document.getElementById('npLibraryImage').value = '';
    document.getElementById('npImagePreviewImg').src = url;
    document.getElementById('npImagePreviewLabel').textContent = `Your upload: ${file.name}`;
    document.getElementById('npImagePreview').style.display = 'block';
}

function clearProductImage() {
    document.getElementById('npLibraryImage').value = '';
    const f = document.getElementById('npImage');
    if (f) f.value = '';
    const p = document.getElementById('npImagePreview');
    if (p) p.style.display = 'none';
}

/* ============================================================
   FARMER: ADD PRODUCT
============================================================ */

async function addProduct(event) {

    if (event && event.preventDefault) event.preventDefault();

    const name = (document.getElementById('npName')?.value || '').trim();
    const price = parseFloat(document.getElementById('npPrice')?.value || '0');
    const quantity = parseInt(document.getElementById('npQty')?.value || '0', 10);
    const location = (document.getElementById('npLoc')?.value || '').trim();

    if (!name || !price || !quantity || !location) {
        showToast('Fill in product name, price, quantity and location.');
        return false;
    }

    try {
        const formData = new FormData();
        formData.append('name', name);
        formData.append('category', (document.getElementById('npCategory')?.value || '').trim());
        formData.append('description', (document.getElementById('npDesc')?.value || '').trim());
        formData.append('price_per_kg', price);
        formData.append('quantity_kg', quantity);
        formData.append('location', location);
        const libId = (document.getElementById('npLibraryImage')?.value || '').trim();
        if (libId) formData.append('library_image', libId);
        const fileInput = document.getElementById('npImage');
        if (fileInput && fileInput.files && fileInput.files[0]) {
            formData.append('image', fileInput.files[0]);
        }
        await apiFetch('/api/products/', { method: 'POST', body: formData });

        document.getElementById('addProductForm').reset();
        clearProductImage();
        showToast(`${name} listed on the marketplace ✔`);

        await loadMyProducts();
        await loadProducts();
        await loadSummary();
    } catch (err) {
        showToast('Could not add product: ' + err.message);
    }

    return false;
}


/* ============================================================
   ADMIN: CONTENT FORMS
============================================================ */

function toggleAdminContentForm() {

    const type = document.getElementById('adminContentType')?.value;
    const weatherForm = document.getElementById('adminWeatherForm');
    const tipForm = document.getElementById('adminTipForm');

    if (weatherForm) weatherForm.style.display = type === 'weather' ? 'grid' : 'none';
    if (tipForm) tipForm.style.display = type === 'tip' ? 'grid' : 'none';
}


async function createAdminWeather(event) {

    if (event && event.preventDefault) event.preventDefault();

    try {
        await apiFetch('/api/admin/weather-alerts/', {
            method: 'POST',
            body: JSON.stringify({
                region: document.getElementById('awRegion').value.trim(),
                severity: document.getElementById('awSeverity').value,
                headline: document.getElementById('awHeadline').value.trim(),
                detail: document.getElementById('awDetail').value.trim(),
                starts_at: new Date(document.getElementById('awStartsAt').value).toISOString()
            })
        });
        showToast('Weather alert published ✔');
        loadWeatherAlerts();
    } catch (err) {
        showToast('Could not publish alert: ' + err.message);
    }

    return false;
}


async function createAdminTip(event) {

    if (event && event.preventDefault) event.preventDefault();

    try {
        await apiFetch('/api/admin/farming-tips/', {
            method: 'POST',
            body: JSON.stringify({
                title: document.getElementById('atTitle').value.trim(),
                icon: document.getElementById('atIcon').value.trim() || '🌱',
                body: document.getElementById('atBody').value.trim()
            })
        });
        showToast('Farming tip published ✔');
        loadTips();
    } catch (err) {
        showToast('Could not publish tip: ' + err.message);
    }

    return false;
}


function openResetModal() {
    const modal = document.getElementById('resetModal');
    if (modal) modal.classList.add('active');
}


function closeResetModal() {
    const modal = document.getElementById('resetModal');
    if (modal) modal.classList.remove('active');
}


function sendContact() {
    return sendContactMessage();
}


function closeModal() {
    ['contactModal', 'appModal'].forEach(id => {
        const modal = document.getElementById(id);
        if (modal) modal.classList.remove('active');
    });
}


/* ---- Generic in-app modal (used by payments, replies, edit forms) ---- */
let modalConfirmHandler = null;

function openModal({ title, body, confirmText, onConfirm }) {
    setText('appModalTitle', title || '');
    const bodyEl = document.getElementById('appModalBody');
    if (bodyEl) bodyEl.innerHTML = body || '';
    const btn = document.getElementById('appModalConfirm');
    if (btn) btn.textContent = confirmText || 'Confirm';
    modalConfirmHandler = onConfirm || null;
    const modal = document.getElementById('appModal');
    if (modal) modal.classList.add('active');
}


function runModalConfirm() {
    if (typeof modalConfirmHandler === 'function') modalConfirmHandler();
}


function handleResetRequest(event) {

    if (event && event.preventDefault) event.preventDefault();

    const email = (document.getElementById('resetRequestEmail')?.value || '').trim();
    const errBox = document.getElementById('resetRequestError');

    if (errBox) errBox.textContent = '';

    if (!email) {
        if (errBox) errBox.textContent = 'Enter your email address.';
        return false;
    }

    fetch('/api/auth/password-reset/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email })
    })
        .then(res => res.json())
        .then(() => {
            const confirmEmail = document.getElementById('resetConfirmEmail');
            if (confirmEmail) confirmEmail.value = email;

            document.getElementById('resetRequestForm').style.display = 'none';
            document.getElementById('resetConfirmForm').style.display = 'block';
            document.getElementById('resetModalTitle').textContent = '🔑 Set a New Password';

            showToast('Verification code sent. Check your email.');
        })
        .catch(err => {
            if (errBox) errBox.textContent = 'Could not send the code: ' + err.message;
        });

    return false;
}


function handleResetConfirm(event) {

    if (event && event.preventDefault) event.preventDefault();

    const email = (document.getElementById('resetConfirmEmail')?.value || '').trim();
    const code = (document.getElementById('resetConfirmCode')?.value || '').trim();
    const newPassword = document.getElementById('resetConfirmPassword')?.value || '';
    const errBox = document.getElementById('resetConfirmError');

    if (errBox) errBox.textContent = '';

    if (!code || newPassword.length < 8) {
        if (errBox) errBox.textContent = 'Enter the 6-digit code and a password of at least 8 characters.';
        return false;
    }

    fetch('/api/auth/password-reset-confirm/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, code, new_password: newPassword })
    })
        .then(async res => {
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'Could not reset the password');

            closeResetModal();
            showToast('Password updated — you can log in now ✔');
        })
        .catch(err => {
            if (errBox) errBox.textContent = err.message;
        });

    return false;
}


function handleNewsletterSubscribe(e) {

    e.preventDefault();

    const input = document.getElementById('newsletterEmail');

    if (input && input.value.trim()) {

        showToast(
            'Welcome to the Smart Agric community! Check your inbox soon.'
        );

        input.value = '';
    }

    return false;
}


/* ============================================================
   FARMER PRODUCT EDIT / TOGGLE / DELETE
============================================================ */
function openEditProductModal(productId) {
    const p = (appState.myProducts || []).find(item => item.id === productId);
    if (!p) return;
    openModal({
        title: `Edit Product — ${p.name}`,
        body: `
          <div class="form-grid">
            <div><label>Product Name</label><input id="epName" class="input" value="${esc(p.name)}"></div>
            <div><label>Category</label><input id="epCategory" class="input" value="${esc(p.category || '')}"></div>
            <div><label>Price (KSh/kg)</label><input id="epPrice" class="input" type="number" min="0" step="0.01" value="${esc(p.price_per_kg)}"></div>
            <div><label>Quantity (kg)</label><input id="epQty" class="input" type="number" min="0" value="${esc(p.quantity_kg)}"></div>
            <div><label>Location</label><input id="epLoc" class="input" value="${esc(p.location)}"></div>
            <div><label>Status</label>
              <select id="epStatus" class="select">
                <option value="active" ${p.status === 'active' ? 'selected' : ''}>Active</option>
                <option value="low_stock" ${p.status === 'low_stock' ? 'selected' : ''}>Low Stock</option>
                <option value="sold_out" ${p.status === 'sold_out' ? 'selected' : ''}>Sold Out</option>
                <option value="inactive" ${p.status === 'inactive' ? 'selected' : ''}>Inactive</option>
              </select>
            </div>
            <div style="grid-column:1/-1;"><label>Description</label><textarea id="epDesc" class="input" rows="2">${esc(p.description || '')}</textarea></div>
            <div style="grid-column:1/-1;"><label>Replace Image (optional)</label><input id="epImage" type="file" accept="image/*"></div>
          </div>`,
        confirmText: 'Save Changes',
        onConfirm: async () => {
            const fd = new FormData();
            fd.append('name', document.getElementById('epName').value.trim());
            fd.append('category', document.getElementById('epCategory').value.trim());
            fd.append('price_per_kg', document.getElementById('epPrice').value);
            fd.append('quantity_kg', document.getElementById('epQty').value);
            fd.append('location', document.getElementById('epLoc').value.trim());
            fd.append('status', document.getElementById('epStatus').value);
            fd.append('description', document.getElementById('epDesc').value.trim());
            const img = document.getElementById('epImage')?.files?.[0];
            if (img) fd.append('image', img);

            const token = localStorage.getItem('agric_access');
            const res = await fetch(`/api/products/${productId}/`, {
                method: 'PATCH',
                headers: token ? { Authorization: `Bearer ${token}` } : {},
                body: fd,
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || 'Could not update product');
            }
            closeModal();
            showToast('Product updated ✔');
            await Promise.all([loadMyProducts(), loadProducts(), loadSummary()]);
        }
    });
}


async function toggleProductActiveStatus(productId, currentStatus) {
    const nextStatus = currentStatus === 'inactive' ? 'active' : 'inactive';
    try {
        await apiFetch(`/api/products/${productId}/`, {
            method: 'PATCH',
            body: JSON.stringify({ status: nextStatus }),
        });
        showToast(`Product ${nextStatus === 'active' ? 'activated' : 'deactivated'} ✔`);
        await Promise.all([loadMyProducts(), loadProducts(), loadSummary()]);
    } catch (err) {
        showToast('Could not update product: ' + err.message);
    }
}


async function deleteFarmerProduct(productId) {
    if (!confirm('Delete this product listing? This cannot be undone.')) return;
    try {
        await apiFetch(`/api/products/${productId}/`, { method: 'DELETE' });
        showToast('Product deleted ✔');
        await Promise.all([loadMyProducts(), loadProducts(), loadSummary()]);
    } catch (err) {
        showToast('Could not delete product: ' + err.message);
    }
}


/* ============================================================
   BUYER ORDER DETAILS & CANCEL + QUICK MESSAGING
============================================================ */
function viewOrderDetails(orderId) {
    const o = (appState.buyerOrders || []).find(item => item.id === orderId);
    if (!o) return;
    openModal({
        title: `Order Details — ${o.order_reference || 'ORD-' + o.id}`,
        body: `
          <div class="rec-list">
            <div class="rec-item" style="justify-content:space-between;"><span>Product</span><b>${esc(o.product_name)} (${o.quantity_kg}kg)</b></div>
            <div class="rec-item" style="justify-content:space-between;"><span>Seller</span><b>${esc(o.farmer_name)}</b></div>
            <div class="rec-item" style="justify-content:space-between;"><span>Product Subtotal</span><b>${money(o.total_price)}</b></div>
            <div class="rec-item" style="justify-content:space-between;"><span>Delivery Fee</span><b>${money(o.delivery_fee)}</b></div>
            <div class="rec-item" style="justify-content:space-between;"><span>Grand Total</span><b>${money(o.grand_total)}</b></div>
            <div class="rec-item" style="justify-content:space-between;"><span>Delivery Address</span><b>${esc(o.delivery_address || '—')}</b></div>
            <div class="rec-item" style="justify-content:space-between;"><span>Payment Status</span>${paymentPill(o.payment_status)}</div>
            <div class="rec-item" style="justify-content:space-between;"><span>Admin Approval</span>${approvalPill(o.approval_status)}</div>
            <div class="rec-item" style="justify-content:space-between;"><span>Delivery Status</span>${statusPill(o.status)}</div>
          </div>`,
        confirmText: 'Find Driver for Order',
        onConfirm: () => {
            closeModal();
            switchView('finddriver');
        }
    });
}


async function cancelBuyerOrder(orderId) {
    if (!confirm(`Cancel Order #ORD-${orderId}?`)) return;
    try {
        await apiFetch(`/api/orders/${orderId}/cancel/`, { method: 'POST' });
        showToast('Order cancelled ✔');
        await Promise.all([loadBuyerOrders(), loadSummary(), loadProducts()]);
    } catch (err) {
        showToast('Could not cancel order: ' + err.message);
    }
}


function openQuickMessageModal(recipientId, recipientName, ctx = {}) {
    openModal({
        title: `Message ${recipientName || 'User'}`,
        body: `
          <label class="field-label">Message</label>
          <textarea id="quickMsgBody" class="input" rows="3" placeholder="Write your message…"></textarea>`,
        confirmText: 'Send Message',
        onConfirm: async () => {
            const body = (document.getElementById('quickMsgBody')?.value || '').trim();
            if (!body) throw new Error('Please enter a message.');
            await apiFetch('/api/messages/', {
                method: 'POST',
                body: JSON.stringify({
                    recipient: recipientId,
                    product: ctx.product || null,
                    job: ctx.job || null,
                    transport_request: ctx.transport_request || null,
                    order: ctx.order || null,
                    body,
                }),
            });
            closeModal();
            showToast('Message sent ✔');
            if (document.getElementById('view-messages')?.classList.contains('active')) {
                loadMessages();
            }
        }
    });
}


function openNewMessageModal() {
    openModal({
        title: '✉️ Start a New Conversation',
        body: `
          <p class="muted" style="margin-bottom:8px;">Enter the recipient user ID or use “Contact Farmer” on any product, “Message Customer” on a delivery, or “Message Applicant” on a job.</p>
          <label class="field-label">Recipient User ID</label>
          <input id="nmRecipientId" class="input" type="number" min="1" placeholder="e.g. 2">
          <label class="field-label">Message</label>
          <textarea id="nmBody" class="input" rows="3" placeholder="Write your message…"></textarea>`,
        confirmText: 'Send Message',
        onConfirm: async () => {
            const recipient = Number(document.getElementById('nmRecipientId')?.value);
            const body = (document.getElementById('nmBody')?.value || '').trim();
            if (!recipient || !body) throw new Error('Recipient ID and message are required.');
            await apiFetch('/api/messages/', {
                method: 'POST',
                body: JSON.stringify({ recipient, body }),
            });
            closeModal();
            showToast('Message sent ✔');
            loadMessages();
        }
    });
}


/* ============================================================
   BUYER: FIND A DRIVER & TRANSPORT REQUESTS
============================================================ */
async function loadFindDrivers() {
    const grid = document.getElementById('findDriversGrid');
    const trBody = document.getElementById('buyerTransportBody');
    const loc = (document.getElementById('driverSearchLoc')?.value || '').trim();
    const vtype = (document.getElementById('driverFilterVehicle')?.value || '').trim();

    if (grid) {
        const qs = new URLSearchParams();
        if (loc) qs.set('location', loc);
        if (vtype) qs.set('vehicle_type', vtype);
        try {
            const drivers = unwrap(await apiFetch('/api/drivers/' + (qs.toString() ? `?${qs}` : '')));
            appState.verifiedDrivers = drivers;
            grid.innerHTML = drivers.length
                ? drivers.map(d => {
                    const vList = (d.vehicles || []).map(v => `${esc(v.vehicle_type_display || v.vehicle_type)} (${v.max_capacity_kg}kg)`).join(', ') || 'No available vehicles listed';
                    const firstVehicleId = d.vehicles && d.vehicles[0] ? d.vehicles[0].id : null;
                    return `
                      <div class="card">
                        <div class="card-body">
                          <div style="display:flex;justify-content:space-between;align-items:center;">
                            <strong>🚚 ${esc(d.full_name)}</strong>
                            <span class="pill good">Verified</span>
                          </div>
                          <div class="meta" style="margin-top:6px;">📍 ${esc(d.town)}, ${esc(d.county)} · ⭐ ${esc(d.average_rating)}</div>
                          <div class="meta">🛣️ Routes: ${esc(d.areas_served)}</div>
                          <div class="meta">🚛 Vehicles: ${vList}</div>
                          <div style="margin-top:10px;">
                            <button class="btn small gold block" onclick="openRequestDeliveryModal(${d.id}, ${firstVehicleId || 'null'})">Request This Driver</button>
                          </div>
                        </div>
                      </div>`;
                }).join('')
                : emptyNote('No verified available drivers match your search right now.');
        } catch (err) {
            grid.innerHTML = emptyNote('Could not load drivers: ' + err.message);
        }
    }

    if (trBody) {
        try {
            const reqs = unwrap(await apiFetch('/api/transport-requests/'));
            trBody.innerHTML = reqs.length
                ? reqs.map(r => `
                    <tr>
                      <td><b>#${r.id}</b> · ${esc(r.product_name)}</td>
                      <td>${esc(r.pickup_town)} → ${esc(r.destination_town)}</td>
                      <td>${r.quantity_kg} kg</td>
                      <td>${money(r.proposed_transport_fee)}</td>
                      <td>${esc(r.driver_name || 'Open to Drivers')}${r.vehicle_label ? `<br><span class="muted">${esc(r.vehicle_label)}</span>` : ''}</td>
                      <td>${statusPill(r.transport_status)}</td>
                      <td>${['pending', 'driver_requested'].includes(r.transport_status) ? `<button class="btn small danger" onclick="cancelTransportRequest(${r.id})">Cancel</button>` : '—'}</td>
                    </tr>`).join('')
                : '<tr><td colspan="7">No delivery requests yet.</td></tr>';
        } catch (err) {
            trBody.innerHTML = '<tr><td colspan="7">Could not load delivery requests.</td></tr>';
        }
    }
}


function openRequestDeliveryModal(driverId = null, vehicleId = null) {
    const orders = (appState.buyerOrders || []).filter(o => o.status !== 'cancelled');
    const orderOptions = '<option value="">Custom Produce (not linked to an order)</option>' +
        orders.map(o => `<option value="${o.id}">${esc(o.order_reference || 'ORD-' + o.id)} — ${esc(o.product_name)} (${o.quantity_kg}kg)</option>`).join('');

    openModal({
        title: '🚚 Request Delivery',
        body: `
          <div class="form-grid">
            <div style="grid-column:1/-1;"><label>Order (optional)</label><select id="rdOrder" class="select">${orderOptions}</select></div>
            <div><label>Produce / Cargo</label><input id="rdCargo" class="input" placeholder="e.g. 50kg Tomatoes"></div>
            <div><label>Weight (kg)</label><input id="rdWeight" class="input" type="number" min="1" value="50"></div>
            <div><label>Pickup Location *</label><input id="rdPickup" class="input" placeholder="e.g. Kiambu Farm"></div>
            <div><label>Delivery Destination *</label><input id="rdDest" class="input" placeholder="e.g. Westlands, Nairobi"></div>
            <div><label>Delivery Fee (KSh) *</label><input id="rdFee" class="input" type="number" min="50" value="500"></div>
            <div><label>Pickup Date</label><input id="rdDate" class="input" type="date"></div>
            <div style="grid-column:1/-1;"><label>Special Instructions</label><textarea id="rdNotes" class="input" rows="2" placeholder="Fragile produce, call on arrival…"></textarea></div>
          </div>`,
        confirmText: 'Submit Delivery Request',
        onConfirm: async () => {
            const payload = {
                order: document.getElementById('rdOrder').value || null,
                cargo_description: document.getElementById('rdCargo').value.trim(),
                quantity_kg: Number(document.getElementById('rdWeight').value || 10),
                pickup_location: document.getElementById('rdPickup').value.trim(),
                destination: document.getElementById('rdDest').value.trim(),
                proposed_transport_fee: Number(document.getElementById('rdFee').value || 250),
                preferred_pickup_date: document.getElementById('rdDate').value || undefined,
                special_instructions: document.getElementById('rdNotes').value.trim(),
                preferred_driver: driverId || null,
                preferred_vehicle: vehicleId || null,
            };
            await apiFetch('/api/transport-requests/', {
                method: 'POST',
                body: JSON.stringify(payload),
            });
            closeModal();
            showToast('Delivery request submitted ✔');
            loadFindDrivers();
        }
    });
}


async function cancelTransportRequest(id) {
    if (!confirm('Cancel this delivery request?')) return;
    try {
        await apiFetch(`/api/transport-requests/${id}/cancel/`, { method: 'POST' });
        showToast('Delivery request cancelled ✔');
        loadFindDrivers();
    } catch (err) {
        showToast('Could not cancel request: ' + err.message);
    }
}


/* ============================================================
   DRIVER: VEHICLES CRUD, DELIVERY STATUS, PROFILE & AVAILABILITY
============================================================ */
function openVehicleModal(vehicleId = null) {
    const v = vehicleId ? (appState.driverVehicles || []).find(item => item.id === vehicleId) : null;
    openModal({
        title: v ? `Edit Vehicle — ${v.registration_number}` : '🚛 Add New Vehicle',
        body: `
          <div class="form-grid">
            <div><label>Registration Number *</label><input id="vhReg" class="input" placeholder="e.g. KDA 123A" value="${esc(v ? v.registration_number : '')}"></div>
            <div><label>Vehicle Type *</label>
              <select id="vhType" class="select">
                <option value="motorcycle" ${v?.vehicle_type === 'motorcycle' ? 'selected' : ''}>Motorcycle</option>
                <option value="tuktuk" ${v?.vehicle_type === 'tuktuk' ? 'selected' : ''}>Tuk-tuk</option>
                <option value="pickup" ${v?.vehicle_type === 'pickup' ? 'selected' : ''}>Pickup</option>
                <option value="van" ${v?.vehicle_type === 'van' ? 'selected' : ''}>Van</option>
                <option value="small_truck" ${v?.vehicle_type === 'small_truck' ? 'selected' : ''}>Small Truck</option>
                <option value="medium_truck" ${v?.vehicle_type === 'medium_truck' ? 'selected' : ''}>Medium Truck</option>
                <option value="large_truck" ${v?.vehicle_type === 'large_truck' ? 'selected' : ''}>Large Truck</option>
              </select>
            </div>
            <div><label>Make &amp; Model *</label><input id="vhModel" class="input" placeholder="e.g. Toyota Hilux" value="${esc(v ? v.make_model : '')}"></div>
            <div><label>Year *</label><input id="vhYear" class="input" type="number" min="1970" max="2030" value="${esc(v ? v.year : new Date().getFullYear())}"></div>
            <div><label>Carrying Capacity (kg) *</label><input id="vhCap" class="input" type="number" min="10" value="${esc(v ? v.max_capacity_kg : 1000)}"></div>
            <div><label>Availability</label>
              <select id="vhAvail" class="select">
                <option value="available" ${v?.availability_status === 'available' ? 'selected' : ''}>Available</option>
                <option value="in_use" ${v?.availability_status === 'in_use' ? 'selected' : ''}>In Use</option>
                <option value="maintenance" ${v?.availability_status === 'maintenance' ? 'selected' : ''}>Under Maintenance</option>
                <option value="unavailable" ${v?.availability_status === 'unavailable' ? 'selected' : ''}>Unavailable</option>
              </select>
            </div>
            <div><label><input id="vhIns" type="checkbox" ${v?.insurance_status ? 'checked' : ''}> Insured</label></div>
            <div><label><input id="vhInsp" type="checkbox" ${v?.inspection_status ? 'checked' : ''}> Inspection Passed</label></div>
            <div style="grid-column:1/-1;"><label>Vehicle Photo</label><input id="vhPhoto" type="file" accept="image/*"></div>
          </div>`,
        confirmText: v ? 'Save Vehicle' : 'Add Vehicle',
        onConfirm: async () => {
            const fd = new FormData();
            fd.append('registration_number', document.getElementById('vhReg').value.trim());
            fd.append('vehicle_type', document.getElementById('vhType').value);
            fd.append('make_model', document.getElementById('vhModel').value.trim());
            fd.append('year', document.getElementById('vhYear').value);
            fd.append('max_capacity_kg', document.getElementById('vhCap').value);
            fd.append('availability_status', document.getElementById('vhAvail').value);
            fd.append('insurance_status', document.getElementById('vhIns').checked ? 'true' : 'false');
            fd.append('inspection_status', document.getElementById('vhInsp').checked ? 'true' : 'false');
            const photo = document.getElementById('vhPhoto')?.files?.[0];
            if (photo) fd.append('photo', photo);

            const token = localStorage.getItem('agric_access');
            const url = v ? `/api/driver/vehicles/${v.id}/` : '/api/driver/vehicles/';
            const res = await fetch(url, {
                method: v ? 'PATCH' : 'POST',
                headers: token ? { Authorization: `Bearer ${token}` } : {},
                body: fd,
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                const firstMsg = err.detail || Object.values(err).flat().join(' ') || 'Could not save vehicle';
                throw new Error(firstMsg);
            }
            closeModal();
            showToast(v ? 'Vehicle updated ✔' : 'Vehicle added ✔');
            await Promise.all([loadDriverVehicles(), loadSummary()]);
        }
    });
}


async function toggleVehicleAvailability(vehicleId, cur) {
    const next = cur === 'available' ? 'unavailable' : 'available';
    try {
        await apiFetch(`/api/driver/vehicles/${vehicleId}/`, {
            method: 'PATCH',
            body: JSON.stringify({ availability_status: next }),
        });
        showToast(`Vehicle marked ${next} ✔`);
        await Promise.all([loadDriverVehicles(), loadSummary()]);
    } catch (err) {
        showToast('Could not update vehicle: ' + err.message);
    }
}


async function deleteDriverVehicle(vehicleId) {
    if (!confirm('Delete this vehicle?')) return;
    try {
        await apiFetch(`/api/driver/vehicles/${vehicleId}/`, { method: 'DELETE' });
        showToast('Vehicle deleted ✔');
        await Promise.all([loadDriverVehicles(), loadSummary()]);
    } catch (err) {
        showToast('Could not delete vehicle: ' + err.message);
    }
}


async function updateDriverDeliveryStatus(jobId, newStatus, btn) {
    if (btn) btn.disabled = true;
    try {
        await apiFetch(`/api/transport/${jobId}/status/`, {
            method: 'PATCH',
            body: JSON.stringify({ status: newStatus }),
        });
        showToast(`Delivery #${jobId} updated to ${newStatus.replace(/_/g, ' ')} ✔`);
        await loadDriverDeliveries();
        loadSummary();
    } catch (err) {
        if (btn) btn.disabled = false;
        showToast('Could not update delivery: ' + err.message);
    }
}


async function saveDriverProfile(event) {
    event.preventDefault();
    const fd = new FormData();
    fd.append('first_name', document.getElementById('drvEditFirstName').value.trim());
    fd.append('last_name', document.getElementById('drvEditLastName').value.trim());
    fd.append('phone', document.getElementById('drvEditPhone').value.trim());
    fd.append('county', document.getElementById('drvEditCounty').value.trim());
    fd.append('town', document.getElementById('drvEditTown').value.trim());
    fd.append('driving_license_class', document.getElementById('drvEditClass').value.trim());
    fd.append('experience_years', document.getElementById('drvEditExp').value || 0);
    fd.append('areas_served', document.getElementById('drvEditAreas').value.trim());
    fd.append('is_available', document.getElementById('drvEditAvailable').value);
    const av = document.getElementById('drvEditAvatar')?.files?.[0];
    if (av) fd.append('avatar', av);
    const lic = document.getElementById('drvEditLicense')?.files?.[0];
    if (lic) fd.append('driving_license_photo', lic);

    try {
        const token = localStorage.getItem('agric_access');
        const res = await fetch('/api/driver/profile/', {
            method: 'PATCH',
            headers: token ? { Authorization: `Bearer ${token}` } : {},
            body: fd,
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || 'Could not update profile');
        }
        showToast('Driver profile updated ✔');
        await Promise.all([loadDriverProfile(), loadSummary()]);
    } catch (err) {
        showToast(err.message);
    }
    return false;
}


async function toggleDriverAvailability() {
    const cur = appState.driverProfile?.is_available ?? appState.summary?.is_available ?? true;
    try {
        await apiFetch('/api/driver/profile/', {
            method: 'PATCH',
            body: JSON.stringify({ is_available: !cur }),
        });
        showToast(`You are now ${!cur ? 'Available' : 'Unavailable'} for deliveries ✔`);
        await Promise.all([loadSummary(), loadDriverProfile()]);
    } catch (err) {
        showToast('Could not update availability: ' + err.message);
    }
}


/* ============================================================
   SMART AGRIC JOBS: POST, MY JOBS, APPLICANTS, FIND & APPLY
============================================================ */
function initPostJobForm() {
    const contactEl = document.getElementById('pjContact');
    if (contactEl && !contactEl.value && appState.user) {
        contactEl.value = appState.user.phone || appState.user.email || '';
    }
}


function resetPostJobForm() {
    const form = document.getElementById('postJobForm');
    if (form) form.reset();
    const editId = document.getElementById('pjEditId');
    if (editId) editId.value = '';
    setText('pjSubmitBtn', 'Publish Job Advertisement');
}


async function submitJobPosting(event) {
    event.preventDefault();
    const editId = document.getElementById('pjEditId')?.value;
    const payload = {
        title: document.getElementById('pjTitle').value.trim(),
        category: document.getElementById('pjCategory').value,
        location: document.getElementById('pjLocation').value.trim(),
        workers_needed: Number(document.getElementById('pjWorkers').value || 1),
        employment_type: document.getElementById('pjEmpType').value,
        payment_amount: Number(document.getElementById('pjPayAmount').value || 0),
        payment_arrangement: document.getElementById('pjPayArr').value,
        start_date: document.getElementById('pjStartDate').value || null,
        duration: document.getElementById('pjDuration').value.trim(),
        application_deadline: document.getElementById('pjDeadline').value || null,
        contact_info: document.getElementById('pjContact').value.trim(),
        required_skills: document.getElementById('pjSkills').value.trim(),
        description: document.getElementById('pjDesc').value.trim(),
    };
    try {
        const url = editId ? `/api/jobs/${editId}/` : '/api/jobs/';
        await apiFetch(url, {
            method: editId ? 'PATCH' : 'POST',
            body: JSON.stringify(payload),
        });
        showToast(editId ? 'Job advertisement updated ✔' : 'Job advertisement published ✔');
        resetPostJobForm();
        switchView('myjobs');
    } catch (err) {
        showToast('Could not save job: ' + err.message);
    }
    return false;
}


async function loadMyJobs() {
    const body = document.getElementById('myJobsBody');
    if (!body) return;
    try {
        const jobs = unwrap(await apiFetch('/api/jobs/mine/'));
        appState.myJobs = jobs;
        body.innerHTML = jobs.length
            ? jobs.map(j => `
                <tr>
                  <td><b>${esc(j.title)}</b></td>
                  <td>${esc(j.category_display || j.category)}</td>
                  <td>${esc(j.location)}</td>
                  <td>${money(j.payment_amount)} <span class="muted">${esc(j.payment_arrangement_display || '')}</span></td>
                  <td>${statusPill(j.status)}</td>
                  <td><button class="btn small outline" onclick="openJobApplicantsModal(${j.id})">View (${j.applications_count || 0})</button></td>
                  <td>
                    <div class="inline-actions" style="gap:4px;flex-wrap:wrap;">
                      <button class="btn small outline" onclick="editJobPosting(${j.id})">Edit</button>
                      ${j.status === 'open' ? `<button class="btn small outline" onclick="closeJobPosting(${j.id})">Close</button>` : ''}
                      <button class="btn small danger" onclick="deleteJobPosting(${j.id})">Delete</button>
                    </div>
                  </td>
                </tr>`).join('')
            : '<tr><td colspan="7">You have not posted any jobs yet. Click “+ Post a Job” above.</td></tr>';
    } catch (err) {
        body.innerHTML = '<tr><td colspan="7">Could not load your jobs.</td></tr>';
    }
}


function editJobPosting(jobId) {
    const j = (appState.myJobs || []).find(item => item.id === jobId);
    if (!j) return;
    switchView('postjob');
    document.getElementById('pjEditId').value = j.id;
    document.getElementById('pjTitle').value = j.title || '';
    document.getElementById('pjCategory').value = j.category || 'general_farm_work';
    document.getElementById('pjLocation').value = j.location || '';
    document.getElementById('pjWorkers').value = j.workers_needed || 1;
    document.getElementById('pjEmpType').value = j.employment_type || 'casual';
    document.getElementById('pjPayAmount').value = j.payment_amount || 0;
    document.getElementById('pjPayArr').value = j.payment_arrangement || 'per_day';
    document.getElementById('pjStartDate').value = j.start_date || '';
    document.getElementById('pjDuration').value = j.duration || '';
    document.getElementById('pjDeadline').value = j.application_deadline || '';
    document.getElementById('pjContact').value = j.contact_info || '';
    document.getElementById('pjSkills').value = j.required_skills || '';
    document.getElementById('pjDesc').value = j.description || '';
    setText('pjSubmitBtn', 'Save Job Changes');
}


async function closeJobPosting(jobId) {
    if (!confirm('Close applications for this job?')) return;
    try {
        await apiFetch(`/api/jobs/${jobId}/close/`, { method: 'POST' });
        showToast('Job applications closed ✔');
        loadMyJobs();
    } catch (err) {
        showToast(err.message);
    }
}


async function deleteJobPosting(jobId) {
    if (!confirm('Delete this job advertisement?')) return;
    try {
        await apiFetch(`/api/jobs/${jobId}/`, { method: 'DELETE' });
        showToast('Job deleted ✔');
        loadMyJobs();
    } catch (err) {
        showToast(err.message);
    }
}


async function openJobApplicantsModal(jobId) {
    try {
        const apps = unwrap(await apiFetch(`/api/jobs/${jobId}/applications/`));
        openModal({
            title: `👥 Job Applicants (${apps.length})`,
            body: apps.length
                ? `<div class="rec-list" style="max-height:380px;overflow:auto;">
                    ${apps.map(a => `
                      <div class="rec-item" style="flex-direction:column;align-items:stretch;gap:6px;">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                          <strong>${esc(a.applicant_name)} (${esc(a.applicant_role)})</strong>
                          ${statusPill(a.status)}
                        </div>
                        <div class="meta">📞 ${esc(a.phone)} · 📍 ${esc(a.location || '—')}</div>
                        <div class="meta"><b>Skills:</b> ${esc(a.skills || '—')} · <b>Experience:</b> ${esc(a.experience || '—')}</div>
                        ${a.cover_note ? `<div class="meta"><b>Note:</b> ${esc(a.cover_note)}</div>` : ''}
                        ${a.cv_file ? `<div><a href="${esc(a.cv_file)}" target="_blank" class="btn small outline">📄 Download CV</a></div>` : ''}
                        <div class="inline-actions" style="gap:6px;flex-wrap:wrap;margin-top:4px;">
                          <button class="btn small outline" onclick="updateJobAppStatus(${a.id}, 'under_review', ${jobId})">Review</button>
                          <button class="btn small gold" onclick="updateJobAppStatus(${a.id}, 'shortlisted', ${jobId})">Shortlist</button>
                          <button class="btn small" style="background:var(--leaf-700);color:#fff;" onclick="updateJobAppStatus(${a.id}, 'accepted', ${jobId})">Accept</button>
                          <button class="btn small danger" onclick="updateJobAppStatus(${a.id}, 'rejected', ${jobId})">Reject</button>
                          <button class="btn small outline" onclick="closeModal();openQuickMessageModal(${a.applicant}, '${esc(a.applicant_name)}', {job:${jobId}})">✉️ Message</button>
                        </div>
                      </div>`).join('')}
                   </div>`
                : emptyNote('No applications received for this job yet.'),
            confirmText: 'Close',
            onConfirm: closeModal,
        });
    } catch (err) {
        showToast('Could not load applicants: ' + err.message);
    }
}


async function updateJobAppStatus(appId, newStatus, jobId) {
    try {
        await apiFetch(`/api/job-applications/${appId}/status/`, {
            method: 'PATCH',
            body: JSON.stringify({ status: newStatus }),
        });
        showToast(`Applicant marked ${newStatus.replace(/_/g, ' ')} ✔`);
        openJobApplicantsModal(jobId);
        loadMyJobs();
    } catch (err) {
        showToast(err.message);
    }
}


async function loadFindJobs() {
    const listEl = document.getElementById('findJobsList');
    const appsBody = document.getElementById('myApplicationsBody');
    const qs = new URLSearchParams();
    const q = (document.getElementById('jobSearchQ')?.value || '').trim();
    const loc = (document.getElementById('jobFilterLoc')?.value || '').trim();
    const cat = (document.getElementById('jobFilterCat')?.value || '').trim();
    const empType = (document.getElementById('jobFilterType')?.value || '').trim();
    const minPay = (document.getElementById('jobFilterMinPay')?.value || '').trim();
    const datePosted = (document.getElementById('jobFilterDate')?.value || '').trim();
    if (q) qs.set('search', q);
    if (loc) qs.set('location', loc);
    if (cat) qs.set('category', cat);
    if (empType) qs.set('employment_type', empType);
    if (minPay) qs.set('min_payment', minPay);
    if (datePosted) qs.set('date_posted', datePosted);

    if (listEl) {
        try {
            const jobs = unwrap(await apiFetch('/api/jobs/' + (qs.toString() ? `?${qs}` : '')));
            appState.openJobs = jobs;
            listEl.innerHTML = jobs.length
                ? jobs.map(j => `
                    <div class="rec-item" style="align-items:flex-start;flex-direction:column;gap:6px;">
                      <div style="display:flex;justify-content:space-between;width:100%;align-items:center;flex-wrap:wrap;gap:6px;">
                        <strong style="font-size:1rem;">💼 ${esc(j.title)}</strong>
                        <span class="pill good">${money(j.payment_amount)} · ${esc(j.payment_arrangement_display || '')}</span>
                      </div>
                      <div class="meta">👤 ${esc(j.employer_name)} (${esc(j.employer_type)}) · 📍 ${esc(j.location)} · 🏷️ ${esc(j.category_display)} · ⏱️ ${esc(j.employment_type_display)}</div>
                      <p style="margin:2px 0;font-size:0.84rem;">${esc(j.description)}</p>
                      <div class="meta">🛠️ Skills: ${esc(j.required_skills || 'Open')} · 👥 Vacancies: ${j.workers_needed} · 📅 Deadline: ${esc(j.application_deadline || 'Open')}</div>
                      <div style="display:flex;gap:8px;margin-top:6px;">
                        ${j.has_applied
                            ? `<span class="pill warn">Applied (${esc(j.my_application_status || 'submitted').replace(/_/g, ' ')})</span>`
                            : `<button class="btn small gold" onclick="openApplyJobModal(${j.id})">Apply Now</button>`}
                        <button class="btn small outline" onclick="openQuickMessageModal(${j.employer}, '${esc(j.employer_name)}', {job:${j.id}})">✉️ Message Employer</button>
                      </div>
                    </div>`).join('')
                : emptyNote('No job advertisements match your filters right now.');
        } catch (err) {
            listEl.innerHTML = emptyNote('Could not load jobs: ' + err.message);
        }
    }

    if (appsBody) {
        try {
            const apps = unwrap(await apiFetch('/api/job-applications/mine/'));
            appsBody.innerHTML = apps.length
                ? apps.map(a => `
                    <tr>
                      <td><b>${esc(a.job_title)}</b></td>
                      <td>${esc(a.employer_name)}</td>
                      <td>${esc(a.job_location)}</td>
                      <td>${new Date(a.created_at).toLocaleDateString()}</td>
                      <td>${statusPill(a.status)}</td>
                      <td>
                        <div class="inline-actions" style="gap:4px;">
                          <button class="btn small outline" onclick="openQuickMessageModal(${a.employer_id}, '${esc(a.employer_name)}', {job:${a.job}})">Message</button>
                          ${!['accepted', 'rejected', 'withdrawn'].includes(a.status) ? `<button class="btn small danger" onclick="withdrawJobApp(${a.id})">Withdraw</button>` : ''}
                        </div>
                      </td>
                    </tr>`).join('')
                : '<tr><td colspan="6">You have not applied for any jobs yet.</td></tr>';
        } catch (err) {
            appsBody.innerHTML = '<tr><td colspan="6">Could not load applications.</td></tr>';
        }
    }
}


function openApplyJobModal(jobId) {
    const j = (appState.openJobs || []).find(item => item.id === jobId);
    const u = appState.user || {};
    openModal({
        title: `Apply for: ${j ? j.title : 'Job'}`,
        body: `
          <div class="form-grid">
            <div><label>Full Name *</label><input id="appName" class="input" value="${esc(u.username || '')}"></div>
            <div><label>Phone Number *</label><input id="appPhone" class="input" value="${esc(u.phone || '')}"></div>
            <div><label>Email</label><input id="appEmail" class="input" value="${esc(u.email || '')}"></div>
            <div><label>Location</label><input id="appLoc" class="input" value="${esc(u.location || '')}"></div>
            <div style="grid-column:1/-1;"><label>Relevant Skills</label><input id="appSkills" class="input" placeholder="e.g. Driving licence class BCE, 3 years produce delivery"></div>
            <div style="grid-column:1/-1;"><label>Experience</label><textarea id="appExp" class="input" rows="2" placeholder="Describe your relevant work experience…"></textarea></div>
            <div style="grid-column:1/-1;"><label>Cover Note</label><textarea id="appNote" class="input" rows="2" placeholder="Why are you a good fit?"></textarea></div>
            <div style="grid-column:1/-1;"><label>Upload CV (optional PDF/image)</label><input id="appCv" type="file" accept=".pdf,image/*"></div>
          </div>`,
        confirmText: 'Submit Application',
        onConfirm: async () => {
            const fd = new FormData();
            fd.append('applicant_name', document.getElementById('appName').value.trim());
            fd.append('phone', document.getElementById('appPhone').value.trim());
            fd.append('email', document.getElementById('appEmail').value.trim());
            fd.append('location', document.getElementById('appLoc').value.trim());
            fd.append('skills', document.getElementById('appSkills').value.trim());
            fd.append('experience', document.getElementById('appExp').value.trim());
            fd.append('cover_note', document.getElementById('appNote').value.trim());
            const cv = document.getElementById('appCv')?.files?.[0];
            if (cv) fd.append('cv_file', cv);

            const token = localStorage.getItem('agric_access');
            const res = await fetch(`/api/jobs/${jobId}/apply/`, {
                method: 'POST',
                headers: token ? { Authorization: `Bearer ${token}` } : {},
                body: fd,
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || 'Could not submit application');
            }
            closeModal();
            showToast('Application submitted successfully ✔');
            loadFindJobs();
        }
    });
}


async function withdrawJobApp(appId) {
    if (!confirm('Withdraw this job application?')) return;
    try {
        await apiFetch(`/api/job-applications/${appId}/withdraw/`, { method: 'POST' });
        showToast('Application withdrawn ✔');
        loadFindJobs();
    } catch (err) {
        showToast(err.message);
    }
}
