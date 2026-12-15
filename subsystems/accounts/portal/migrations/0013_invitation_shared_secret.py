from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0012_invitation_shared_keys"),
    ]

    operations = [
        migrations.AddField(
            model_name="invitation",
            name="shared_secret",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
    ]
