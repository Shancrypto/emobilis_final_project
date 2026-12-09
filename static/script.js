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


    document.getElementById('chipName').textContent =
        (user && user.username) ||
        (user && user.email) ||
        '—';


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


function productThumb(product) {
    if (product.image) return product.image;
    const category = (product.category || product.name || '').toLowerCase();
    if (category.includes('tomato')) return 'https://images.unsplash.com/photo-1546094096-0df4bcaaa337?auto=format&fit=crop&w=300&q=70';
    if (category.includes('maize') || category.includes('grain')) return 'https://images.unsplash.com/photo-1551754655-cd27e38d2076?auto=format&fit=crop&w=300&q=70';
    if (category.includes('onion')) return 'https://images.unsplash.com/photo-1508747703725-719777637510?auto=format&fit=crop&w=300&q=70';
    if (category.includes('cabbage') || category.includes('vegetab')) return 'https://images.unsplash.com/photo-1597362925123-77861d3fbac7?auto=format&fit=crop&w=300&q=70';
    if (category.includes('fruit')) return 'https://images.unsplash.com/photo-1519996529931-28324d5a630e?auto=format&fit=crop&w=300&q=70';
    return 'https://images.unsplash.com/photo-1500937386664-56d1dfef3854?auto=format&fit=crop&w=300&q=70';
}


function listingCard(product, actionsHtml) {
    const verified = product.farmer_verified
        ? ' <span class="pill good">Verified</span>'
        : '';
    return `
      <div class="listing-card">
        <div class="thumb" style="background-image:url('${esc(productThumb(product))}')"></div>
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
        setText('buyerFavCount', data.favorite_farmers);
        setText('buyerMsgCount', data.unread_messages);
        setText('homeBuyerOrders', data.my_orders);

        const badge = document.getElementById('msgDot');
        if (badge) badge.style.display = data.unread_messages ? 'block' : 'none';
    }

    if (data.role === 'farmer') {
        setText('farmerIncomeHome', money(data.total_income));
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
    if (order.payment_status === 'paid') {
        return `<button class="btn small outline" onclick="viewOrderReceipt(${order.id})">View Receipt</button>`;
    }
    if (order.status === 'cancelled' || order.approval_status === 'rejected') {
        return '<span class="muted">—</span>';
    }
    if (order.payment_status === 'pending') {
        return `<div class="inline-actions"><span class="muted">⏳ Awaiting PIN</span><button class="btn small outline" onclick="openPayModal(${order.id})">Retry / Check</button></div>`;
    }
    return `<button class="btn small gold" onclick="openPayModal(${order.id})">Pay with M-Pesa</button>`;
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
    const config = await ensurePaymentConfig();

    const simulateControls = config.mode === 'simulate'
        ? `<div class="banner warn" style="margin-top:10px;font-weight:600;">
             🧪 Sandbox Simulator Mode
             <div style="margin-top:6px;">
               <label style="font-size:0.78rem;">Test Outcome:</label>
               <select id="simOutcome" class="select" style="margin-top:4px;">
                 <option value="success">Successful Payment (PIN Confirmed)</option>
                 <option value="cancelled">Cancelled by User (Code 1032)</option>
                 <option value="failed">Failed Payment (Insufficient Funds)</option>
               </select>
             </div>
           </div>`
        : '';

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
            <p class="meta" style="font-size:0.8rem;color:var(--ink-soft);margin-top:8px;">
              Pay into the central Smart Agric account via M-Pesa STK Push.
            </p>
            ${simulateControls}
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

    const list = document.getElementById('messagesList');
    if (!list) return;

    const messages = unwrap(await apiFetch('/api/messages/'));
    const me = appState.user || {};

    appState.messages = messages;

    const unread = messages.filter(m => !m.is_read && m.recipient === me.id).length;
    const badge = document.getElementById('msgDot');

    if (badge) badge.style.display = unread ? 'block' : 'none';

    list.innerHTML = messages.length
        ? messages.map(m => {
            const outgoing = m.sender === me.id;
            return `
              <div class="rec-item" style="align-items:flex-start;">
                <span class="emoji">${outgoing ? '📤' : '📥'}</span>
                <div style="flex:1;">
                  <strong>${outgoing ? 'To' : 'From'} ${esc(outgoing ? m.recipient_name : m.sender_name)}</strong>
                  <p style="margin:3px 0 0;font-size:0.84rem;color:var(--ink);font-weight:500;">${esc(m.body)}</p>
                  <span style="font-size:0.72rem;color:var(--ink-soft);">${new Date(m.created_at).toLocaleString()}</span>
                </div>
                ${!outgoing && !m.is_read ? '<span class="pill warn">New</span>' : ''}
                ${!outgoing ? `<button class="btn small outline" onclick="markMessageRead(${m.id}, this)">Mark read</button>` : ''}
              </div>`;
        }).join('')
        : emptyNote('No messages yet. Use “Contact Farmer” on a listing to start a conversation.');

    setText('buyerMsgCount', unread);
}


async function markMessageRead(id, button) {
    try {
        await apiFetch(`/api/messages/${id}/`, {
            method: 'PATCH',
            body: JSON.stringify({ is_read: true })
        });
        if (button) button.remove();
        loadMessages();
        showToast('Message marked as read');
    } catch (err) {
        showToast('Could not update the message: ' + err.message);
    }
}


/* ============================================================
   FARMER: PRODUCTS, ORDERS, DELIVERY, ANALYTICS, TIPS, EXPERT
============================================================ */

async function loadMyProducts() {

    const table = document.getElementById('myProductsTable');
    if (!table) return;

    const body = table.querySelector('tbody');
    const products = unwrap(await apiFetch('/api/products/mine/'));

    body.innerHTML = products.length
        ? products.map(p => `
            <tr>
              <td>${esc(p.name)}</td>
              <td>${money(p.price_per_kg)}</td>
              <td>${p.quantity_kg}</td>
              <td>${esc(p.location)}</td>
              <td>${statusPill(p.status)}</td>
            </tr>`).join('')
        : '<tr><td colspan="5">You have not added any products yet — use the form below.</td></tr>';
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

    setText('driverActiveCount', data.active_jobs);
    setText('driverAvailableCount', data.available_jobs);
    setText('driverCompletedCount', data.completed_jobs);
    setText('driverEarningsCount', money(data.total_earnings));
    setText('driverRatingCount', `${data.average_rating} ★`);
    setText('driverVehicleCount', (data.vehicles || []).length);

    setText('homeDriverActive', data.active_jobs);
    setText('homeDriverJobs', data.available_jobs);
    setText('homeDriverEarnings', Number(data.total_earnings || 0).toLocaleString('en-KE'));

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

    const data = appState.summary || await loadSummary();

    list.innerHTML = (data.active_deliveries || []).length
        ? data.active_deliveries.map(deliveryRecItem).join('')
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

    const data = appState.summary || await loadSummary();
    const vehicles = data.vehicles || [];

    body.innerHTML = vehicles.length
        ? vehicles.map(v => `
            <tr>
              <td>${esc(v.name)}</td>
              <td>${esc(v.type)}</td>
              <td>${Number(v.capacity_kg).toLocaleString()} kg</td>
              <td>${v.insurance ? '<span class="pill good">Valid</span>' : '<span class="pill bad">Missing</span>'}</td>
              <td>${v.inspected ? '<span class="pill good">Passed</span>' : '<span class="pill warn">Pending</span>'}</td>
              <td>${v.availability === 'Available' ? '<span class="pill good">Available</span>' : `<span class="pill">${esc(v.availability)}</span>`}</td>
            </tr>`).join('')
        : '<tr><td colspan="6">No vehicles registered yet. Add one from your driver profile.</td></tr>';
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

    const data = appState.summary || await loadSummary();

    if (data.role !== 'driver') return;

    setText('drvName', data.display_name);
    setText('drvStatus', (data.verification_status || '').replace(/_/g, ' '));
    setText('drvCounty', data.county || '—');
    setText('drvTown', data.town || '—');
    setText('drvClass', data.license_class || '—');
    setText('drvExperience', `${data.experience_years} years`);
    setText('drvAreas', data.areas_served || '—');

    const docs = document.getElementById('driverDocsList');

    if (docs) {
        docs.innerHTML = `
          <div class="rec-item">📄 Update your licence, logbook and insurance with the Smart Agric team so farmers and buyers can trust you. Your profile is used across every delivery.</div>`;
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

    const config = await ensurePaymentConfig();
    const simBox = document.getElementById('checkoutSimControls');
    if (simBox) {
        simBox.innerHTML = config.mode === 'simulate'
            ? `<div class="banner warn" style="font-weight:600;">
                 🧪 Sandbox Simulator Mode:
                 <select id="checkoutSimOutcome" class="select" style="margin-top:6px;">
                   <option value="success">Successful Payment (PIN Confirmed)</option>
                   <option value="cancelled">Cancelled by User (Code 1032)</option>
                   <option value="failed">Failed Payment (Insufficient Funds)</option>
                 </select>
               </div>`
            : '';
    }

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
                ? `<div class="rec-list" style="max-height:320px;overflow:auto;">
                    ${items.map(n => `
                      <div class="rec-item" style="align-items:flex-start;${n.is_read ? '' : 'border-color:var(--leaf-600);background:#eef7f0;'}">
                        <span class="emoji">${n.notification_type === 'order_approved' ? '✅' : n.notification_type === 'order_rejected' ? '❌' : '💳'}</span>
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
        await apiFetch('/api/products/', {
            method: 'POST',
            body: JSON.stringify({
                name,
                category: (document.getElementById('npCategory')?.value || '').trim(),
                description: (document.getElementById('npDesc')?.value || '').trim(),
                price_per_kg: price,
                quantity_kg: quantity,
                location
            })
        });

        document.getElementById('addProductForm').reset();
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