from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0014_invitation_email"),
    ]

    operations = [
        migrations.AddField(
            model_name="invitation",
            name="progress",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
