from rest_framework import serializers
from .models import User, Address

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id','email','username','first_name','last_name','phone','date_of_birth',
                  'date_joined','user_type','password','is_verified']
        read_only_fields = ['date_joined','is_verified']
        extra_kwargs = {'password': {'write_only': True, 'min_length': 8, 'trim_whitespace':False}}

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=getattr(self.instance,'pk',None)).exists():
            raise serializers.ValidationError('Email already registered.')
        return email

    def validate_user_type(self, value):
        if self.instance or value not in ('CUSTOMER','RESTAURANT_OWNER'):
            raise serializers.ValidationError('Invalid role.')
        return value

    def validate_password(self, value):
        if self.instance:
            raise serializers.ValidationError('Use change password.')
        return value

class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = '__all__'
        read_only_fields = ['user']
