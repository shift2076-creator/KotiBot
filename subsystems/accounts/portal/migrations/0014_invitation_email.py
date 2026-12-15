from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0013_invitation_shared_secret"),
    ]

    operations = [
        migrations.AddField(
            model_name="invitation",
            name="email",
            field=models.CharField(blank=True, default="", max_length=254),
        ),
    ]
