from django.db import models as m


class Config(m.Model):
    cutoff = m.CharField(max_length=5, default="17:30")
    cafe = m.CharField(max_length=180, default="开投大厦海树咖啡")
    tea = m.CharField(max_length=180, default="钦禧茶馆")
    dining = m.CharField(max_length=180, default="公司饭堂")
    payment = m.CharField(max_length=300, default="请联系管理员扫码补差")
    qr = m.CharField(max_length=100, blank=True)
    weekend = m.BooleanField(default=False)
    revision = m.IntegerField(default=0)


class Admin(m.Model):
    roles = m.JSONField(default=list)
    enabled = m.BooleanField(default=True)
    name = m.CharField(max_length=100, unique=True)
    password = m.TextField()
    epoch = m.IntegerField(default=1)


class Staff(m.Model):
    name = m.CharField(max_length=80)
    dept = m.CharField(max_length=120)
    phones = m.TextField()
    suffix = m.JSONField(default=list)
    payer = m.CharField(max_length=150, blank=True)
    active = m.BooleanField(default=True)
    archived = m.BooleanField(default=False)
    remark = m.TextField(blank=True)
    pref = m.JSONField(default=list)
    epoch = m.IntegerField(default=1)

    @property
    def company(self):
        return self.payer or (
            "广西海树物资有限公司"
            if self.dept == "海树团队"
            else "广西弘泰供应链有限公司"
        )


class Price(m.Model):
    since = m.DateField(unique=True)
    cents = m.JSONField()


class Day(m.Model):
    date = m.DateField(unique=True)
    cutoff = m.DateTimeField()
    state = m.CharField(max_length=12, default="未发布")
    menu = m.JSONField()
    rev = m.IntegerField(default=1)
    frozen = m.JSONField(null=True)


class Meal(m.Model):
    staff = m.ForeignKey(Staff, on_delete=m.PROTECT)
    day = m.ForeignKey(Day, on_delete=m.PROTECT)
    slot = m.PositiveSmallIntegerField()
    choice = m.CharField(max_length=40)
    snapshot = m.JSONField()
    personal = m.IntegerField()
    subsidy = m.IntegerField()
    version = m.PositiveIntegerField(default=1)
    issued = m.BooleanField(default=False)
    changed = m.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("staff", "day", "slot")]


class Entry(m.Model):
    staff = m.ForeignKey(Staff, on_delete=m.PROTECT)
    month = m.CharField(max_length=7, db_index=True)
    value = m.IntegerField()
    kind = m.CharField(max_length=40)
    key = m.CharField(max_length=128, unique=True)
    note = m.TextField(blank=True)
    at = m.DateTimeField()


class Product(m.Model):
    name = m.CharField(max_length=160)
    category = m.CharField(max_length=40)
    price = m.PositiveIntegerField()
    stock = m.PositiveIntegerField(null=True)
    active = m.BooleanField(default=True)
    image = m.CharField(max_length=100, blank=True)
    description = m.TextField(blank=True)
    pickup = m.CharField(max_length=200, blank=True)


class Purchase(m.Model):
    staff = m.ForeignKey(Staff, on_delete=m.PROTECT)
    month = m.CharField(max_length=7)
    dept = m.CharField(max_length=120)
    lines = m.JSONField()
    total = m.IntegerField()
    used = m.IntegerField()
    extra = m.IntegerField()
    paid = m.BooleanField(default=False)
    status = m.CharField(max_length=24)
    note = m.TextField(blank=True)
    refund = m.IntegerField(default=0)
    at = m.DateTimeField()


class Reception(m.Model):
    info = m.JSONField()
    status = m.CharField(max_length=30, default="待处理")
    decision = m.TextField(blank=True)
    at = m.DateTimeField()


class Guest(m.Model):
    drink_site = m.CharField(max_length=180, blank=True, default="")
    request = m.OneToOneField(Reception, null=True, on_delete=m.PROTECT)
    day = m.ForeignKey(Day, on_delete=m.PROTECT)
    slot = m.PositiveSmallIntegerField()
    code = m.CharField(max_length=40)
    qty = m.PositiveIntegerField()
    price = m.PositiveIntegerField()
    company = m.CharField(max_length=150)
    host = m.CharField(max_length=160)
    reason = m.TextField()
    late = m.BooleanField(default=False)
    status = m.CharField(max_length=30)
    at = m.DateTimeField()


class Notice(m.Model):
    staff = m.ForeignKey(Staff, on_delete=m.CASCADE)
    message = m.TextField()
    seen = m.BooleanField(default=False)
    at = m.DateTimeField()


class Closing(m.Model):
    month = m.CharField(max_length=7)
    version = m.PositiveIntegerField()
    actor = m.CharField(max_length=100)
    reason = m.TextField()
    data = m.JSONField()
    archive = m.BinaryField()
    digest = m.CharField(max_length=64)
    at = m.DateTimeField()

    class Meta:
        unique_together = [("month", "version")]


class Audit(m.Model):
    actor = m.CharField(max_length=120)
    action = m.CharField(max_length=60)
    at = m.DateTimeField()
    detail = m.JSONField()
    token = m.CharField(max_length=180, unique=True)
    result = m.JSONField(default=dict)


class DeviceCode(m.Model):
    staff = m.OneToOneField(Staff, on_delete=m.CASCADE)
    digest = m.CharField(max_length=64)
    expires = m.DateTimeField()
    epoch = m.IntegerField()


class LoginEvent(m.Model):
    at = m.DateTimeField(db_index=True)
    actor = m.CharField(max_length=100)
    result = m.CharField(max_length=80)
    source = m.CharField(max_length=20)


class ServiceState(m.Model):
    stamp = m.DateTimeField(null=True)
    error = m.CharField(max_length=100, blank=True)
    queued = m.BooleanField(default=False)
