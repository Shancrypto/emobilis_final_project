from django.urls import path, include
from rest_framework.routers import DefaultRouter
from agricapp import views
from agricapp import auth_api as auth_views
from agricapp import payment_views
from agricapp import jobs_views
from agricapp import logistics_views

router = DefaultRouter()

router.register(r'products', views.ProductViewSet, basename='product')
router.register(r'product-images', views.ProductImageViewSet, basename='productimage')
router.register(r'orders', views.OrderViewSet, basename='order')
router.register(r'favorite-farms', views.FavoriteFarmViewSet, basename='favoritefarm')
router.register(r'messages', views.MessageViewSet, basename='message')
router.register(r'farming-tips', views.FarmingTipViewSet, basename='farmingtip')
router.register(r'weather-alerts', views.WeatherAlertViewSet, basename='weatheralert')
router.register(r'market-prices', views.MarketPriceViewSet, basename='marketprice')
router.register(r'disease-reports', views.DiseaseReportViewSet, basename='diseasereport')
router.register(r'expert-questions', views.ExpertQuestionViewSet, basename='expertquestion')

# Admin Routes
router.register(r'admin/users', views.AdminUserViewSet, basename='adminuser')
router.register(r'admin/products', views.AdminProductViewSet, basename='adminproduct')
router.register(r'admin/orders', views.AdminOrderViewSet, basename='adminorder')
router.register(r'admin/weather-alerts', views.AdminWeatherAlertViewSet, basename='adminweatheralert')
router.register(r'admin/farming-tips', views.AdminFarmingTipViewSet, basename='adminfarmingtip')
router.register(r'admin/disease-reports', views.AdminDiseaseReportViewSet, basename='admindiseasereport')
router.register(r'admin/messages', views.AdminMessageViewSet, basename='adminmessage')
router.register(r'admin/questions', views.AdminExpertQuestionViewSet, basename='adminquestion')
router.register(r'admin/payments', payment_views.AdminPaymentViewSet, basename='adminpayment')

# Transport jobs (driver accept / decline)
router.register(r'transport', views.TransportRequestViewSet, basename='transportrequest')
router.register(r'transport-requests', logistics_views.BuyerTransportViewSet, basename='buyertransport')
router.register(r'drivers', logistics_views.DriverDirectoryViewSet, basename='driverdirectory')
router.register(r'driver/vehicles', logistics_views.DriverVehicleViewSet, basename='drivervehicle')
router.register(r'jobs', jobs_views.JobPostingViewSet, basename='job')
router.register(r'job-applications', jobs_views.JobApplicationViewSet, basename='jobapplication')
router.register(r'payments', payment_views.PaymentViewSet, basename='payment')
router.register(r'notifications', payment_views.PaymentNotificationViewSet, basename='notification')

urlpatterns = [
    path('', views.index, name='index'),

    # Auth & analytics endpoints
    path('api/auth/register/', views.RegisterView.as_view(), name='register'),
    path('api/auth/signup/', auth_views.api_signup, name='api_signup'),
    path('api/auth/login/', auth_views.api_login, name='api_login'),
    path('api/auth/logout/', auth_views.api_logout, name='api_logout'),

    path(
        'api/analytics/sales/',
        views.SalesAnalyticsView.as_view(),
        name='sales-analytics'
    ),

    path(
        'api/dashboard/summary/',
        views.DashboardSummaryView.as_view(),
        name='dashboard-summary'
    ),

    # Cart & Checkout
    path('api/orders/quote/', payment_views.CheckoutQuoteView.as_view(), name='order-quote'),
    path('api/orders/checkout/', payment_views.CheckoutOrdersView.as_view(), name='order-checkout'),

    # Payments (M-Pesa)
    path('api/driver/profile/', logistics_views.DriverProfileAPIView.as_view(), name='driver-profile-api'),
    path('api/payments/config/', payment_views.PaymentConfigView.as_view(), name='payment-config'),
    path('api/payments/initiate/', payment_views.InitiatePaymentView.as_view(), name='payment-initiate'),
    path(
        'api/payments/mpesa/callback/',
        payment_views.mpesa_callback,
        name='mpesa-callback',
    ),
    path(
        'api/orders/<int:pk>/payments/',
        payment_views.OrderPaymentsView.as_view(),
        name='order-payments',
    ),

    # All API routes
    path('api/', include(router.urls)),
]
