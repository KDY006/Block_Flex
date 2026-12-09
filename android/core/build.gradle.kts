plugins {
    kotlin("jvm")
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin.compilerOptions.jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)

dependencies {
    testImplementation("junit:junit:4.13.2")
}

tasks.test {
    val examples = rootProject.file("../examples")
    inputs.dir(examples)
    systemProperty("blockflex.examples", examples.absolutePath)
}
