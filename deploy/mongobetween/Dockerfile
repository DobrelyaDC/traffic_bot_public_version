# Start from the latest golang base image
FROM golang:latest

# Set the Current Working Directory inside the container
WORKDIR /app

# This is necessary if the package is private
# ENV GOPRIVATE=github.com/coinbase/

# Download and install the latest MongoBetween
RUN go install github.com/coinbase/mongobetween@latest

# This will copy all files from your project to the Docker environment
COPY . .

# Expose port to the outside
EXPOSE 27017

# Run the executable
CMD ["mongobetween"]