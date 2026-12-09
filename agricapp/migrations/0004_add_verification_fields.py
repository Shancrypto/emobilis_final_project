# Generated manually for Smart Agric verification system
from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings


class Migration(migrations.Migration):

    dependencies = [
        ('agricapp', '0003_alter_user_role_driverprofile_transportrequest_and_more'),
    ]

    operations = [
        # Add verification status fields to User model
        migrations.AddField(
            model_name='user',
            name='verification_status',
            field=models.CharField(
                choices=[('pending', 'Pending'), ('under_review', 'Under Review'),
                         ('approved', 'Approved'), ('rejected', 'Rejected')],
                default='pending', max_length=15
            ),
        ),
        migrations.AddField(
            model_name='user',
            name='verification_rejection_reason',
            field=models.TextField(blank=True, help_text='Reason for verification rejection'),
        ),
        migrations.AddField(
            model_name='user',
            name='verified_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='user',
            name='verified_by',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='users_verified', to=settings.AUTH_USER_MODEL
            ),
        ),

        # Add verification fields to FarmerProfile
        migrations.AddField(
            model_name='farmerprofile',
            name='national_id',
            field=models.CharField(blank=True, help_text='National ID number', max_length=20),
        ),
        migrations.AddField(
            model_name='farmerprofile',
            name='county',
            field=models.CharField(blank=True, help_text='County in Kenya', max_length=120),
        ),
        migrations.AddField(
            model_name='farmerprofile',
            name='sub_county',
            field=models.CharField(blank=True, help_text='Sub-county', max_length=120),
        ),
        migrations.AddField(
            model_name='farmerprofile',
            name='farm_location',
            field=models.TextField(blank=True, help_text='Detailed farm location'),
        ),
        migrations.AddField(
            model_name='farmerprofile',
            name='agricultural_activities',
            field=models.CharField(blank=True, help_text='Type of agricultural activities', max_length=200),
        ),
        migrations.AddField(
            model_name='farmerprofile',
            name='products_intended',
            field=models.TextField(blank=True, help_text='Products intended to sell'),
        ),
        migrations.AddField(
            model_name='farmerprofile',
            name='national_id_document',
            field=models.ImageField(blank=True, null=True, upload_to='verification_docs/national_id/'),
        ),
        migrations.AddField(
            model_name='farmerprofile',
            name='farm_photo',
            field=models.ImageField(blank=True, null=True, upload_to='verification_docs/farm_photos/'),
        ),
        migrations.AddField(
            model_name='farmerprofile',
            name='cooperative_membership',
            field=models.ImageField(blank=True, null=True, upload_to='verification_docs/cooperative/'),
        ),
        migrations.AddField(
            model_name='farmerprofile',
            name='additional_evidence',
            field=models.ImageField(blank=True, null=True, upload_to='verification_docs/additional/'),
        ),

        # Create BuyerProfile model
        migrations.CreateModel(
            name='BuyerProfile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('county', models.CharField(blank=True, help_text='County in Kenya', max_length=120)),
                ('delivery_location', models.TextField(blank=True, help_text='Default delivery location')),
                ('buyer_category', models.CharField(
                    choices=[('individual', 'Individual'), ('retailer', 'Retailer'),
                             ('wholesaler', 'Wholesaler'), ('restaurant', 'Restaurant'),
                             ('institution', 'Institution'), ('other', 'Other')],
                    default='individual', max_length=20
                )),
                ('business_registration_document', models.ImageField(
                    blank=True, null=True, upload_to='verification_docs/business_registration/'
                )),
                ('user', models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='buyer_profile', to=settings.AUTH_USER_MODEL
                )),
            ],
        ),

        # Add unit_of_measurement and harvest_date to Product
        migrations.AddField(
            model_name='product',
            name='unit_of_measurement',
            field=models.CharField(
                default='kg', help_text='Unit of measurement (kg, bags, crates, tonnes, etc.)',
                max_length=20
            ),
        ),
        migrations.AddField(
            model_name='product',
            name='harvest_date',
            field=models.DateField(blank=True, help_text='Date of harvest where applicable', null=True),
        ),

        # Add verification document fields to DriverProfile
        migrations.AddField(
            model_name='driverprofile',
            name='driving_license_class',
            field=models.CharField(blank=True, help_text='License class (e.g., B, C, CE)', max_length=10),
        ),
        migrations.AddField(
            model_name='driverprofile',
            name='national_id_document',
            field=models.ImageField(blank=True, null=True, upload_to='verification_docs/driver_national_id/'),
        ),
        migrations.AddField(
            model_name='driverprofile',
            name='driving_license_photo',
            field=models.ImageField(blank=True, null=True, upload_to='verification_docs/driving_license/'),
        ),
        migrations.AddField(
            model_name='driverprofile',
            name='vehicle_logbook',
            field=models.ImageField(blank=True, null=True, upload_to='verification_docs/vehicle_logbook/'),
        ),
        migrations.AddField(
            model_name='driverprofile',
            name='insurance_document',
            field=models.ImageField(blank=True, null=True, upload_to='verification_docs/insurance/'),
        ),
    ]
