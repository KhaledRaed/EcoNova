from werkzeug.security import generate_password_hash

# The password you want to hash
password = "Qusai2005"

# Generate the hash, setting the rounds explicitly to 1000000
hashed_password = generate_password_hash(
    password, 
    method='pbkdf2:sha256',
)

# Print the hash
print(hashed_password)