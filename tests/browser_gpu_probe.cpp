#include <vulkan/vulkan.h>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

static void Check(VkResult result, const char* operation) {
    if (result != VK_SUCCESS)
        throw std::runtime_error(std::string(operation) + ": " + std::to_string(result));
}

int main(int argc, char** argv) {
    try {
        if (argc != 2)
            throw std::runtime_error("Pass the verified compute shader path");
        VkApplicationInfo app{};
        app.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO;
        app.pApplicationName = "AERA art GPU diagnostic";
        app.apiVersion = VK_API_VERSION_1_1;
        VkInstanceCreateInfo instance_info{};
        instance_info.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
        instance_info.pApplicationInfo = &app;
        VkInstance instance{};
        Check(vkCreateInstance(&instance_info, nullptr, &instance), "create instance");
        uint32_t count = 0;
        Check(vkEnumeratePhysicalDevices(instance, &count, nullptr), "enumerate GPU count");
        if (count != 1)
            throw std::runtime_error("Expected exactly one explicitly selected GPU");
        VkPhysicalDevice physical{};
        Check(vkEnumeratePhysicalDevices(instance, &count, &physical), "enumerate GPU");
        VkPhysicalDeviceProperties properties{};
        vkGetPhysicalDeviceProperties(physical, &properties);
        if (std::strstr(properties.deviceName, "850") == nullptr)
            throw std::runtime_error("The selected driver did not identify Adreno 850");
        std::cout << "GPU: " << properties.deviceName << " API: " << properties.apiVersion << std::endl;
        vkGetPhysicalDeviceQueueFamilyProperties(physical, &count, nullptr);
        std::vector<VkQueueFamilyProperties> families(count);
        vkGetPhysicalDeviceQueueFamilyProperties(physical, &count, families.data());
        uint32_t family = count;
        for (uint32_t index = 0; index < count; ++index)
            if (families[index].queueFlags & VK_QUEUE_COMPUTE_BIT) { family = index; break; }
        if (family == count)
            throw std::runtime_error("No compute queue");
        float priority = 1.0f;
        VkDeviceQueueCreateInfo queue_info{};
        queue_info.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO;
        queue_info.queueFamilyIndex = family;
        queue_info.queueCount = 1;
        queue_info.pQueuePriorities = &priority;
        VkDeviceCreateInfo device_info{};
        device_info.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO;
        device_info.queueCreateInfoCount = 1;
        device_info.pQueueCreateInfos = &queue_info;
        VkDevice device{};
        Check(vkCreateDevice(physical, &device_info, nullptr, &device), "create GPU device");
        VkQueue queue{};
        vkGetDeviceQueue(device, family, 0, &queue);
        VkBufferCreateInfo buffer_info{};
        buffer_info.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO;
        buffer_info.size = 64 * sizeof(float);
        buffer_info.usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
        VkBuffer buffer{};
        Check(vkCreateBuffer(device, &buffer_info, nullptr, &buffer), "create scratch buffer");
        VkMemoryRequirements requirements{};
        vkGetBufferMemoryRequirements(device, buffer, &requirements);
        VkPhysicalDeviceMemoryProperties memory_properties{};
        vkGetPhysicalDeviceMemoryProperties(physical, &memory_properties);
        uint32_t memory_type = memory_properties.memoryTypeCount;
        constexpr VkMemoryPropertyFlags flags = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
        for (uint32_t index = 0; index < memory_properties.memoryTypeCount; ++index)
            if ((requirements.memoryTypeBits & (1u << index)) && (memory_properties.memoryTypes[index].propertyFlags & flags) == flags) {
                memory_type = index;
                break;
            }
        if (memory_type == memory_properties.memoryTypeCount)
            throw std::runtime_error("No coherent scratch memory");
        VkMemoryAllocateInfo allocation{};
        allocation.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO;
        allocation.allocationSize = requirements.size;
        allocation.memoryTypeIndex = memory_type;
        VkDeviceMemory memory{};
        Check(vkAllocateMemory(device, &allocation, nullptr, &memory), "allocate scratch memory");
        Check(vkBindBufferMemory(device, buffer, memory, 0), "bind scratch memory");
        void* mapped = nullptr;
        Check(vkMapMemory(device, memory, 0, requirements.size, 0, &mapped), "map scratch memory");
        auto* values = static_cast<float*>(mapped);
        for (int index = 0; index < 32; ++index) {
            values[index] = float(index + 1) / 16.0f;
            values[index + 32] = -100.0f;
        }
        VkDescriptorSetLayoutBinding binding{};
        binding.binding = 0;
        binding.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        binding.descriptorCount = 1;
        binding.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
        VkDescriptorSetLayoutCreateInfo set_info{};
        set_info.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
        set_info.bindingCount = 1;
        set_info.pBindings = &binding;
        VkDescriptorSetLayout set_layout{};
        Check(vkCreateDescriptorSetLayout(device, &set_info, nullptr, &set_layout), "create descriptor layout");
        VkPipelineLayoutCreateInfo layout_info{};
        layout_info.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
        layout_info.setLayoutCount = 1;
        layout_info.pSetLayouts = &set_layout;
        VkPipelineLayout layout{};
        Check(vkCreatePipelineLayout(device, &layout_info, nullptr, &layout), "create pipeline layout");
        std::ifstream shader_file(argv[1], std::ios::binary | std::ios::ate);
        const std::streamoff shader_size = shader_file.tellg();
        if (!shader_file || shader_size <= 0 || shader_size > 65536 || shader_size % 4 != 0)
            throw std::runtime_error("Invalid diagnostic shader");
        std::vector<uint32_t> shader(static_cast<size_t>(shader_size) / 4);
        shader_file.seekg(0);
        shader_file.read(reinterpret_cast<char*>(shader.data()), shader_size);
        if (!shader_file)
            throw std::runtime_error("Truncated diagnostic shader");
        VkShaderModuleCreateInfo shader_info{};
        shader_info.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO;
        shader_info.codeSize = static_cast<size_t>(shader_size);
        shader_info.pCode = shader.data();
        VkShaderModule module{};
        Check(vkCreateShaderModule(device, &shader_info, nullptr, &module), "create diagnostic shader");
        VkComputePipelineCreateInfo pipeline_info{};
        pipeline_info.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO;
        pipeline_info.layout = layout;
        pipeline_info.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        pipeline_info.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
        pipeline_info.stage.module = module;
        pipeline_info.stage.pName = "main";
        VkPipeline pipeline{};
        Check(vkCreateComputePipelines(device, VK_NULL_HANDLE, 1, &pipeline_info, nullptr, &pipeline), "compile GPU pipeline");
        VkDescriptorPoolSize pool_size{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1};
        VkDescriptorPoolCreateInfo pool_info{};
        pool_info.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
        pool_info.maxSets = 1;
        pool_info.poolSizeCount = 1;
        pool_info.pPoolSizes = &pool_size;
        VkDescriptorPool pool{};
        Check(vkCreateDescriptorPool(device, &pool_info, nullptr, &pool), "create descriptor pool");
        VkDescriptorSetAllocateInfo set_allocation{};
        set_allocation.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
        set_allocation.descriptorPool = pool;
        set_allocation.descriptorSetCount = 1;
        set_allocation.pSetLayouts = &set_layout;
        VkDescriptorSet set{};
        Check(vkAllocateDescriptorSets(device, &set_allocation, &set), "allocate descriptor set");
        VkDescriptorBufferInfo descriptor_buffer{buffer, 0, buffer_info.size};
        VkWriteDescriptorSet write{};
        write.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        write.dstSet = set;
        write.descriptorCount = 1;
        write.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        write.pBufferInfo = &descriptor_buffer;
        vkUpdateDescriptorSets(device, 1, &write, 0, nullptr);
        VkCommandPoolCreateInfo command_pool_info{};
        command_pool_info.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO;
        command_pool_info.queueFamilyIndex = family;
        VkCommandPool command_pool{};
        Check(vkCreateCommandPool(device, &command_pool_info, nullptr, &command_pool), "create command pool");
        VkCommandBufferAllocateInfo command_allocation{};
        command_allocation.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO;
        command_allocation.commandPool = command_pool;
        command_allocation.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
        command_allocation.commandBufferCount = 1;
        VkCommandBuffer command{};
        Check(vkAllocateCommandBuffers(device, &command_allocation, &command), "allocate command buffer");
        VkCommandBufferBeginInfo begin{};
        begin.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO;
        Check(vkBeginCommandBuffer(command, &begin), "begin command buffer");
        vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
        vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1, &set, 0, nullptr);
        vkCmdDispatch(command, 8, 1, 1);
        VkMemoryBarrier barrier{};
        barrier.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER;
        barrier.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
        barrier.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &barrier, 0, nullptr, 0, nullptr);
        Check(vkEndCommandBuffer(command), "end command buffer");
        VkSubmitInfo submit{};
        submit.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO;
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &command;
        Check(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE), "submit GPU work");
        Check(vkQueueWaitIdle(queue), "complete GPU work");
        for (int index = 0; index < 32; ++index)
            if (!std::isfinite(values[index + 32]) || std::fabs(values[index + 32] - std::sqrt(values[index])) > 0.0002f)
                throw std::runtime_error("GPU vector square-root mismatch at " + std::to_string(index));
        vkUnmapMemory(device, memory);
        vkDestroyCommandPool(device, command_pool, nullptr);
        vkDestroyDescriptorPool(device, pool, nullptr);
        vkDestroyPipeline(device, pipeline, nullptr);
        vkDestroyShaderModule(device, module, nullptr);
        vkDestroyPipelineLayout(device, layout, nullptr);
        vkDestroyDescriptorSetLayout(device, set_layout, nullptr);
        vkDestroyBuffer(device, buffer, nullptr);
        vkFreeMemory(device, memory, nullptr);
        vkDestroyDevice(device, nullptr);
        vkDestroyInstance(instance, nullptr);
        std::cout << "PASS: Adreno 850 initialization, GPU submission and eight four-component SFU checks" << std::endl;
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "FAIL: " << error.what() << std::endl;
        return 1;
    }
}
